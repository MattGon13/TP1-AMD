import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import joblib
import pandas as pd
from sklearn.pipeline import Pipeline

INPUT_COLS = ["period", "institution", "diagnosis", "age_group", "sex"]
TARGET_COLS = ["inpatient_level", "num_inpatient_day", "has_death"]

INPUT_PATH = WORKSPACE_DIR / "01_input" / "_mLDm_00_sns_data_C.csv"
MODELS_PATH = WORKSPACE_DIR / "03_output" / "sns_deployed_models.joblib"
OUTPUT_PATH = WORKSPACE_DIR / "03_output" / "_mLDm_00_sns_data_C_prediction.csv"


def validate_input_df(df: pd.DataFrame) -> None:
    missing_cols = [col for col in INPUT_COLS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required input columns: {missing_cols}")
    if df.empty:
        raise ValueError("Input dataset is empty; at least one observation is required.")
    null_counts = df[INPUT_COLS].isna().sum()
    cols_with_nulls = null_counts[null_counts > 0].to_dict()
    if cols_with_nulls:
        raise ValueError(f"Input dataset contains null values in required columns: {cols_with_nulls}")
    parsed_periods = pd.to_datetime(df["period"], errors="coerce")
    if parsed_periods.isna().any():
        bad_vals = df.loc[parsed_periods.isna(), "period"].unique().tolist()[:5]
        raise ValueError(f"Invalid 'period' values detected (expected YYYY-MM): {bad_vals}")


def get_encoder_categories(transformer):
    if isinstance(transformer, Pipeline):
        for _, step in transformer.steps:
            if hasattr(step, "categories_"):
                return step.categories_
        raise AttributeError("No step with 'categories_' found in Pipeline transformer.")
    return transformer.categories_


def check_unseen_categories(models: dict, df: pd.DataFrame) -> dict:
    prep = models[TARGET_COLS[0]].named_steps["prep"]
    unseen_summary = {}
    for name, transformer, cols in prep.transformers_:
        if name in ("cat", "age"):
            categories_list = get_encoder_categories(transformer)
            for col, cats in zip(cols, categories_list):
                unseen = sorted(set(df[col].unique()) - set(cats), key=str)
                if unseen:
                    unseen_summary[col] = unseen
    return unseen_summary


def run_unseen_value_test(models: dict) -> None:
    synthetic_df = pd.DataFrame(
        [
            {
                "period": "2030-01",
                "institution": "UNSEEN_INSTITUTION_XYZ",
                "diagnosis": 9999,
                "age_group": "[120-150[",
                "sex": "X",
            },
            {
                "period": "2030-06",
                "institution": "UNSEEN_INSTITUTION_ABC",
                "diagnosis": -1,
                "age_group": "UNKNOWN",
                "sex": "U",
            },
        ],
        columns=INPUT_COLS,
    )
    validate_input_df(synthetic_df)
    unseen = check_unseen_categories(models, synthetic_df)
    assert set(unseen.keys()) == {"institution", "diagnosis", "age_group", "sex"}, (
        f"Expected all categorical/age columns to register as unseen, got: {unseen}"
    )

    synth_preds = {}
    for target in TARGET_COLS:
        preds = models[target].predict(synthetic_df[INPUT_COLS])
        assert len(preds) == len(synthetic_df), f"Unexpected prediction length for {target}"
        assert not pd.isna(preds).any(), f"NaN prediction produced for unseen inputs on {target}"
        synth_preds[target] = list(preds)

    print("\nSynthetic unseen-value fallback verification (R10): PASSED")
    print(f"  - Detected unseen values: {unseen}")
    print(f"  - Fallback predictions:   {synth_preds}")


def main() -> None:
    if not MODELS_PATH.exists():
        raise FileNotFoundError(f"Persisted models file not found: {MODELS_PATH}")
    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"Input CSV file not found: {INPUT_PATH}")

    print(f"Loading persisted models from: {MODELS_PATH.relative_to(WORKSPACE_DIR)}")
    models = joblib.load(MODELS_PATH)
    missing_models = [t for t in TARGET_COLS if t not in models]
    if missing_models:
        raise KeyError(f"Persisted models bundle missing targets: {missing_models}")

    print(f"Loading input dataset: {INPUT_PATH.relative_to(WORKSPACE_DIR)}")
    df = pd.read_csv(
        INPUT_PATH,
        dtype={
            "period": str,
            "institution": str,
            "diagnosis": "int32",
            "age_group": str,
            "sex": str,
        },
    )
    validate_input_df(df)
    output_df = df[INPUT_COLS].copy()
    print(f"Input observations loaded and validated: {len(output_df)} rows")

    # Check unseen categories against fitted encoders (evidence for R10)
    unseen_summary = check_unseen_categories(models, output_df)
    if unseen_summary:
        print("Unseen categorical values detected (handled via encoder fallback):")
        for col, vals in unseen_summary.items():
            print(f"  - {col}: {vals}")
    else:
        print("Unseen categorical values check: none detected (all categories seen during training).")

    print("Generating standalone predictions (without retraining)...")
    for target in TARGET_COLS:
        output_df[target] = models[target].predict(output_df[INPUT_COLS])

    output_df["inpatient_level"] = output_df["inpatient_level"].astype(str)
    output_df["num_inpatient_day"] = output_df["num_inpatient_day"].astype(float)
    output_df["has_death"] = output_df["has_death"].astype(int)
    output_df = output_df[INPUT_COLS + TARGET_COLS]

    assert len(output_df) == len(df), "Output row count mismatch."
    assert list(output_df.columns) == INPUT_COLS + TARGET_COLS, "Output column order mismatch."

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output_df.to_csv(OUTPUT_PATH, index=False)

    print(f"Predictions saved to: {OUTPUT_PATH}")
    print(f"Output shape: {output_df.shape}")
    print("\nPrediction summary:")
    print(f"  - inpatient_level counts: {output_df['inpatient_level'].value_counts().to_dict()}")
    print(
        f"  - num_inpatient_day:      mean={output_df['num_inpatient_day'].mean():.2f}, "
        f"min={output_df['num_inpatient_day'].min():.2f}, "
        f"max={output_df['num_inpatient_day'].max():.2f}"
    )
    print(f"  - has_death counts:       {output_df['has_death'].value_counts().to_dict()}")

    # Verify unseen-category fallback with synthetic out-of-vocabulary observations
    run_unseen_value_test(models)


if __name__ == "__main__":
    main()
