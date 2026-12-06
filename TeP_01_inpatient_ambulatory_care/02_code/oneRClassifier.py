import math

import duckdb
from pandas import DataFrame

class OneRClassfier:
  
  def __init__(self, db: duckdb.DuckDBPyConnection) -> None:
    self.__db = db
    self.__rules = {}
    self.__targets = []
    self.__target_metadata = {}
  
  def fit(self, df: DataFrame, targets: list[str]):
    features = df.drop([*targets], axis=1)
    self.__targets = targets
    
    for target in targets:
      self.__target_metadata[target] = []
      lowest_error = math.inf
      selected_rule = DataFrame()
      
      for feature in features.columns:
        matrix: DataFrame = self.__db.sql(f"""
          PIVOT (
            SELECT "{feature}", "{target}"
            FROM df
            WHERE "{target}" IS NOT NULL
          )
          ON "{target}"
          USING COUNT(*)
          GROUP BY "{feature}"
          ORDER BY "{feature}"
        """).df().set_index(feature)
        matrix = matrix.reindex( columns=sorted(matrix.columns) )

        # predict the majority class for each feature value
        rule = matrix.idxmax( axis=1 ).to_frame("pred_y")

        # count observations, correct predictions, and errors
        rule["n_observations"] = matrix.sum(axis=1)
        rule["n_correct"] = matrix.max(axis=1)
        rule["n_errors"] = rule["n_observations"] - rule["n_correct"]
        rule["error"] = rule["n_errors"] / rule["n_observations"]
        error = rule["n_errors"].sum() / rule["n_observations"].sum()
        
        self.__target_metadata[target].append({
          "ruleDF": rule,
          "error": error
        })
        
        if error < lowest_error:
          selected_rule = rule
          lowest_error = error
      
      # "level": {
      #   "a": "min"
      #   "b": "high"
      #   "c": "medium" 
      # }
      
      # "level": {
      #   "feature": feature
      #   "rule": {
      #     "a": "min"
      #     "b": "high"
      #     "c": "medium" 
      #   }
      # }
      self.__rules[target] = {
        "feature": selected_rule.index.name,
        "rule": {feature: sel_target["pred_y"] for feature, sel_target in selected_rule.iterrows()}
      }
        
  def predict(self, X: DataFrame) -> DataFrame:
    y_dict = {}
    for target in self.__targets:
      y_dict[target] = []
      x_col = X[self.__rules[target]["feature"]]
      for value in x_col:
        y_dict[target].append(self.__rules[target]["rule"][value])
        
    return DataFrame(data=y_dict)