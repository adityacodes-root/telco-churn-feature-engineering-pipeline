import argparse
import io
import json

import boto3
import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--input-key", default="raw/my.csv")
    parser.add_argument("--output-prefix", default="processed/customer-churn/")
    parser.add_argument("--target-column", default="Churn")
    return parser.parse_args()


def clean_data(frame, target_column):
    if target_column not in frame.columns:
        raise ValueError(
            f"Target column {target_column!r} was not found. "
            f"Available columns: {frame.columns.tolist()}"
        )

    text_columns = frame.select_dtypes(include=["object", "string"]).columns
    for column in text_columns:
        frame[column] = frame[column].astype("string").str.strip()
        frame[column] = frame[column].replace("", pd.NA)

    print("Dataset shape:", frame.shape)
    print("Column types:\n", frame.dtypes)
    print("Missing values:\n", frame.isna().sum())
    print("Duplicate rows:", int(frame.duplicated().sum()))

    frame = frame.drop_duplicates().copy()
    normalized_columns = {str(column).casefold(): column for column in frame.columns}
    for name in ("tenure", "monthlycharges", "totalcharges"):
        column = normalized_columns.get(name)
        if column is not None:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

    frame = frame.dropna(subset=[target_column]).copy()
    if frame.empty:
        raise ValueError("No rows remain after removing missing target values.")
    return frame


def engineer_features(frame):
    frame = frame.copy()
    normalized_columns = {str(column).casefold(): column for column in frame.columns}
    tenure_column = normalized_columns.get("tenure")
    monthly_charges_column = normalized_columns.get("monthlycharges")

    if tenure_column is not None:
        tenure = pd.to_numeric(frame[tenure_column], errors="coerce")
        frame["TenureGroup"] = pd.cut(
            tenure,
            bins=[-np.inf, 12, 24, 48, np.inf],
            labels=["0-12", "13-24", "25-48", "49+"],
            include_lowest=True,
        )
        if monthly_charges_column is not None:
            monthly_charges = pd.to_numeric(
                frame[monthly_charges_column], errors="coerce"
            )
            frame["EstimatedTotalCharges"] = tenure * monthly_charges

    return frame


def transformed_frame(matrix, preprocessor, index):
    feature_names = preprocessor.get_feature_names_out()
    if sparse.issparse(matrix):
        return pd.DataFrame.sparse.from_spmatrix(
            matrix, index=index, columns=feature_names
        )
    return pd.DataFrame(matrix, index=index, columns=feature_names)


def upload_csv(s3, bucket, key, frame):
    csv_buffer = io.StringIO()
    frame.to_csv(csv_buffer, index=False)
    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=csv_buffer.getvalue(),
        ContentType="text/csv",
    )
    print(f"Uploaded s3://{bucket}/{key}")


def run(args, s3=None):
    s3 = s3 or boto3.client("s3")
    response = s3.get_object(Bucket=args.bucket, Key=args.input_key)
    frame = pd.read_csv(io.BytesIO(response["Body"].read()))
    frame = clean_data(frame, args.target_column)
    frame = engineer_features(frame)

    features = frame.drop(columns=[args.target_column])
    identifier_columns = [
        column
        for column in features.columns
        if str(column).casefold() in {"customerid", "customer_id"}
    ]
    features = features.drop(columns=identifier_columns)
    target = frame[args.target_column]
    target_encoder = None
    if pd.api.types.is_numeric_dtype(target):
        encoded_target = target
        target_classes = None
    else:
        target_encoder = LabelEncoder()
        encoded_target = pd.Series(
            target_encoder.fit_transform(target.astype(str)),
            index=target.index,
            name=args.target_column,
        )
        target_classes = target_encoder.classes_.tolist()

    class_counts = encoded_target.value_counts()
    if len(class_counts) < 2 or class_counts.min() < 2:
        raise ValueError(
            "A stratified train/test split requires at least two target classes "
            "with at least two rows per class."
        )

    x_train, x_test, y_train, y_test = train_test_split(
        features,
        encoded_target,
        test_size=0.2,
        random_state=42,
        stratify=encoded_target,
    )

    numeric_features = x_train.select_dtypes(include=np.number).columns.tolist()
    categorical_features = [
        column for column in x_train.columns if column not in numeric_features
    ]

    transformers = []
    if numeric_features:
        numeric_pipeline = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                ("scaler", StandardScaler()),
            ]
        )
        transformers.append(("numeric", numeric_pipeline, numeric_features))

    if categorical_features:
        categorical_pipeline = Pipeline(
            steps=[
                (
                    "imputer",
                    SimpleImputer(
                        strategy="most_frequent", keep_empty_features=True
                    ),
                ),
                (
                    "onehot",
                    OneHotEncoder(handle_unknown="ignore", sparse_output=True),
                ),
            ]
        )
        transformers.append(
            ("categorical", categorical_pipeline, categorical_features)
        )

    if not transformers:
        raise ValueError("The dataset has no feature columns to preprocess.")

    preprocessor = ColumnTransformer(transformers=transformers)
    x_train_processed = preprocessor.fit_transform(x_train)
    x_test_processed = preprocessor.transform(x_test)
    train_features = transformed_frame(
        x_train_processed, preprocessor, x_train.index
    )
    test_features = transformed_frame(x_test_processed, preprocessor, x_test.index)

    train_output = pd.concat(
        [
            y_train.rename(args.target_column).reset_index(drop=True),
            train_features.reset_index(drop=True),
        ],
        axis=1,
    )
    test_output = pd.concat(
        [
            y_test.rename(args.target_column).reset_index(drop=True),
            test_features.reset_index(drop=True),
        ],
        axis=1,
    )

    output_prefix = args.output_prefix.strip("/")
    if output_prefix:
        output_prefix += "/"
    upload_csv(s3, args.bucket, f"{output_prefix}train/train.csv", train_output)
    upload_csv(s3, args.bucket, f"{output_prefix}test/test.csv", test_output)

    preprocessor_buffer = io.BytesIO()
    joblib.dump(preprocessor, preprocessor_buffer)
    s3.put_object(
        Bucket=args.bucket,
        Key=f"{output_prefix}preprocessor.joblib",
        Body=preprocessor_buffer.getvalue(),
        ContentType="application/octet-stream",
    )
    print(f"Uploaded s3://{args.bucket}/{output_prefix}preprocessor.joblib")

    metadata = {
        "input_key": args.input_key,
        "target_column": args.target_column,
        "train_rows": len(train_output),
        "test_rows": len(test_output),
        "numeric_features": numeric_features,
        "categorical_features": categorical_features,
        "dropped_identifier_columns": identifier_columns,
        "transformed_feature_names": preprocessor.get_feature_names_out().tolist(),
        "target_classes": target_classes,
        "engineered_features": [
            name
            for name in ("EstimatedTotalCharges", "TenureGroup")
            if name in frame.columns
        ],
    }
    s3.put_object(
        Bucket=args.bucket,
        Key=f"{output_prefix}metadata.json",
        Body=json.dumps(metadata, indent=2),
        ContentType="application/json",
    )
    print(f"Uploaded s3://{args.bucket}/{output_prefix}metadata.json")
    return metadata


if __name__ == "__main__":
    run(parse_args())
