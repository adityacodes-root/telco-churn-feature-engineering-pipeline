This project provisions an AWS environment for Experiment 4 of the Cloud-Enabled Intelligent Systems course. Terraform creates a SageMaker notebook instance and a private S3 bucket; the notebook cleans and transforms the Telco Customer Churn dataset and saves the processed data and fitted preprocessing pipeline to S3. This lab practical is a part of the Cloud-Enabled Intelligent Systems course at my University.

## What Terraform creates

- A SageMaker notebook instance (`ml.t3.medium` by default).
- An S3 bucket for the source CSV, notebook files, and processed outputs.
- A SageMaker execution role with access scoped to that bucket.
- S3 public access blocking and server-side encryption.
- The source CSV, preprocessing notebook, helper script, and Python requirements uploaded to S3.

## Requirements

- Terraform 1.5 or later
- An AWS account and credentials configured for Terraform
- Permissions to manage SageMaker notebook instances, IAM roles, and S3
- `Telco-Customer-Churn.csv` in the project directory

## Provision the AWS resources

Run these commands from the project directory:

```powershell
terraform init
terraform fmt -check
terraform validate
terraform plan
terraform apply
```

Default settings:

| Setting | Default |
| --- | --- |
| AWS region | `ap-south-1` |
| Notebook instance type | `ml.t3.medium` |
| Notebook storage | 5 GiB |
| Dataset filename | `Telco-Customer-Churn.csv` |
| S3 input key | `raw/my.csv` |
| S3 output prefix | `processed/customer-churn/` |
| Target column | `Churn` |

You can change these values with Terraform variables. For a different CSV, set `dataset_file` to its filename, `input_key` to the S3 key, and `target_column` to the target column in that file.

## Run the experiment in JupyterLab

1. Get the bucket name and notebook URL:

   ```powershell
   terraform output -raw s3_bucket_name
   terraform output -raw sagemaker_notebook_instance_url
   ```

2. Open the notebook URL and select **Open JupyterLab**.
3. In a JupyterLab terminal, replace the bucket value below with the `s3_bucket_name` output. This downloads the notebook and its helper files, then places them in the directory shown in the JupyterLab file browser:

   ```bash
   cd ~
   BUCKET='paste-bucket-name-here'
   aws s3 ls "s3://$BUCKET/notebooks/"
   aws s3 cp "s3://$BUCKET/notebooks/Experiment_4_Data_Preprocessing.ipynb" .
   aws s3 cp "s3://$BUCKET/scripts/preprocess.py" .
   aws s3 cp "s3://$BUCKET/scripts/requirements.txt" .
   mkdir -p ~/SageMaker
   cp ~/Experiment_4_Data_Preprocessing.ipynb ~/SageMaker/
   cp ~/preprocess.py ~/SageMaker/
   cp ~/requirements.txt ~/SageMaker/
   ```

4. Refresh the JupyterLab file browser, open the `SageMaker` folder, and open `Experiment_4_Data_Preprocessing.ipynb`.
5. Run the notebook cells from top to bottom. The first setup cell uses `%pip install -r requirements.txt` to install packages into the active notebook kernel.

The notebook derives the bucket name from the default Terraform prefix, AWS account, and region. If you changed the Terraform `name_prefix` or `aws_region`, update `BUCKET_NAME` in the notebook's configuration cell to match the `s3_bucket_name` output.

## Workflow and outputs

The notebook reads the CSV from S3 and reports its shape, data types, missing values, and duplicate rows. It trims text fields, removes duplicates and rows with missing targets, and converts the tenure and charge columns to numeric values. For this dataset, `customerID` is excluded as an identifier. When the relevant columns are present, the notebook engineers `EstimatedTotalCharges` and `TenureGroup`.

The data is split into stratified 80/20 training and test sets. The numeric pipeline imputes medians and scales features; the categorical pipeline imputes the most frequent value and one-hot encodes categories. Both pipelines are fitted on the training data only.

The notebook saves the following under `processed/customer-churn/`:

- `train/train.csv`
- `test/test.csv`
- `preprocessor.joblib`
- `metadata.json`

This implementation follows the 80/20 split procedure. The manual's AMT/XGBoost outcome describes a separate tuning experiment and is not part of this preprocessing workflow.

## Dataset attribution

The `Telco-Customer-Churn.csv` dataset is sourced from [Telco Customer Churn on Kaggle](https://www.kaggle.com/datasets/blastchar/telco-customer-churn). Refer to the dataset page for its usage terms.

## Costs and cleanup

To destroy the Terraform resources, first save any results you need and empty the S3 bucket; processed outputs are written by the notebook and are not managed as Terraform objects. Then run:

```powershell
terraform destroy
```
