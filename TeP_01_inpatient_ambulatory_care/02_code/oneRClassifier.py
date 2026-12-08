import math

import duckdb
from pandas import DataFrame


class OneRClassifier:

  def __init__(self, db: duckdb.DuckDBPyConnection) -> None:
    self.__db = db
    self.__rules = {}
    self.__targets = []
    self.__target_metadata = {}
    self.rules_ = {}
    self.target_metadata_ = {}
    self.contingency_matrices_ = {}

  def fit(self, df: DataFrame, targets: list[str]):
    features = df.drop([*targets], axis=1)
    self.__targets = list(targets)
    self.__rules = {}
    self.__target_metadata = {}
    self.rules_ = {}
    self.target_metadata_ = {}
    self.contingency_matrices_ = {}

    for target in targets:
      self.__target_metadata[target] = []
      self.contingency_matrices_[target] = {}
      lowest_error = math.inf
      selected_rule = DataFrame()

      for feature in sorted(features.columns):
        matrix: DataFrame = (
          self.__db.sql(f"""
            PIVOT (
              SELECT "{feature}", "{target}"
              FROM df
              WHERE "{target}" IS NOT NULL
            )
            ON "{target}"
            USING COUNT(*)
            GROUP BY "{feature}"
            ORDER BY "{feature}"
          """)
          .df()
          .set_index(feature)
        )
        matrix = matrix.reindex(columns=sorted(matrix.columns)).fillna(0).astype(int)
        self.contingency_matrices_[target][feature] = matrix

        # predict the majority class for each feature value (deterministic tie-break via sorted columns)
        rule = matrix.idxmax(axis=1).to_frame("pred_y")

        # count observations, correct predictions, and errors
        rule["n_observations"] = matrix.sum(axis=1)
        rule["n_correct"] = matrix.max(axis=1)
        rule["n_errors"] = rule["n_observations"] - rule["n_correct"]
        rule["error"] = rule["n_errors"] / rule["n_observations"]
        error = float(rule["n_errors"].sum() / rule["n_observations"].sum())

        self.__target_metadata[target].append({
          "feature": feature,
          "matrix": matrix,
          "ruleDF": rule,
          "error": error,
        })

        if error < lowest_error:
          selected_rule = rule
          lowest_error = error

      global_majority = df[target].dropna().value_counts().sort_index().idxmax()
      self.__rules[target] = {
        "feature": selected_rule.index.name,
        "rule": {feature: sel_target["pred_y"] for feature, sel_target in selected_rule.iterrows()},
        "default": global_majority,
        "error": lowest_error,
      }

    self.rules_ = self.__rules
    self.target_metadata_ = self.__target_metadata
    return self

  def get_feature_errors(self, target: str) -> DataFrame:
    selected_feature = self.__rules[target]["feature"]
    rows = []
    for entry in self.__target_metadata[target]:
      rule_df = entry["ruleDF"]
      rows.append({
        "feature": entry["feature"],
        "n_observations": int(rule_df["n_observations"].sum()),
        "n_errors": int(rule_df["n_errors"].sum()),
        "error_rate": float(entry["error"]),
        "selected": entry["feature"] == selected_feature,
      })
    return DataFrame(rows).sort_values(["error_rate", "feature"]).reset_index(drop=True)

  def get_contingency_matrix(self, target: str, feature: str | None = None) -> DataFrame:
    feat = feature or self.__rules[target]["feature"]
    return self.contingency_matrices_[target][feat].copy()

  def get_rule_table(self, target: str, feature: str | None = None) -> DataFrame:
    feat = feature or self.__rules[target]["feature"]
    for entry in self.__target_metadata[target]:
      if entry["feature"] == feat:
        return entry["ruleDF"].copy()
    raise KeyError(f"Feature '{feat}' not found for target '{target}'")

  def predict(self, X: DataFrame) -> DataFrame:
    y_dict = {}
    for target in self.__targets:
      y_dict[target] = []
      x_col = X[self.__rules[target]["feature"]]
      rule = self.__rules[target]["rule"]
      default = self.__rules[target]["default"]
      for value in x_col:
        y_dict[target].append(rule.get(value, default))

    return DataFrame(data=y_dict)
