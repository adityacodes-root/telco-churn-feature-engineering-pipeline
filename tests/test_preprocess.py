import io
import json
import unittest
from types import SimpleNamespace

import joblib
import pandas as pd

import preprocess


class MemoryS3:
    def __init__(self, source_csv):
        self.source_csv = source_csv
        self.objects = {}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.source_csv)}

    def put_object(self, Bucket, Key, Body, **kwargs):
        self.objects[Key] = Body


class PreprocessTests(unittest.TestCase):
    def test_run_cleans_engineers_splits_and_uploads_artifacts(self):
        frame = pd.DataFrame(
            {
                "customerID": [f"ID-{index}" for index in range(30)],
                "tenure": list(range(1, 31)),
                "MonthlyCharges": [50.0 + index for index in range(30)],
                "numeric_feature": [
                    None if index == 0 else float(index) for index in range(30)
                ],
                "category": [
                    " Fiber " if index % 2 == 0 else " DSL " for index in range(30)
                ],
                "Churn": ["No" if index % 2 == 0 else "Yes" for index in range(30)],
            }
        )
        frame.loc[1, "category"] = " "
        frame = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
        s3 = MemoryS3(frame.to_csv(index=False).encode("utf-8"))
        args = SimpleNamespace(
            bucket="lab-bucket",
            input_key="raw/my.csv",
            output_prefix="processed/customer-churn/",
            target_column="Churn",
        )

        metadata = preprocess.run(args, s3=s3)

        self.assertEqual(metadata["train_rows"], 23)
        self.assertEqual(metadata["test_rows"], 6)
        self.assertEqual(
            metadata["engineered_features"],
            ["EstimatedTotalCharges", "TenureGroup"],
        )
        self.assertEqual(metadata["dropped_identifier_columns"], ["customerID"])
        self.assertIn("processed/customer-churn/train/train.csv", s3.objects)
        self.assertIn("processed/customer-churn/test/test.csv", s3.objects)

        train = pd.read_csv(
            io.BytesIO(s3.objects["processed/customer-churn/train/train.csv"])
        )
        test = pd.read_csv(
            io.BytesIO(s3.objects["processed/customer-churn/test/test.csv"])
        )
        self.assertEqual(len(train) + len(test), 29)
        self.assertEqual(train["Churn"].value_counts().to_dict(), {0: 11, 1: 12})
        self.assertIn(
            "numeric__EstimatedTotalCharges",
            train.columns,
        )
        self.assertIn(
            "categorical__TenureGroup_0-12",
            train.columns,
        )
        self.assertFalse(any("customerID" in column for column in train.columns))
        self.assertFalse(train.drop(columns=["Churn"]).isna().any().any())

        fitted_preprocessor = joblib.load(
            io.BytesIO(
                s3.objects["processed/customer-churn/preprocessor.joblib"]
            )
        )
        self.assertEqual(
            list(fitted_preprocessor.get_feature_names_out()),
            metadata["transformed_feature_names"],
        )
        uploaded_metadata = json.loads(
            s3.objects["processed/customer-churn/metadata.json"]
        )
        self.assertEqual(uploaded_metadata["target_classes"], ["No", "Yes"])


if __name__ == "__main__":
    unittest.main()
