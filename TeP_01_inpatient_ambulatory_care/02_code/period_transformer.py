import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin


class PeriodFeatureExtractor(BaseEstimator, TransformerMixin):
  def __init__(self, cyclical_month: bool = False):
    self.cyclical_month = cyclical_month

  def fit(self, X, y=None):
    return self

  def transform(self, X):
    df = X.copy()
    period_dt = pd.to_datetime(df["period"])
    df["year"] = period_dt.dt.year
    df["month"] = period_dt.dt.month
    if getattr(self, "cyclical_month", False):
      angle = 2.0 * np.pi * df["month"] / 12.0
      df["month_sin"] = np.sin(angle)
      df["month_cos"] = np.cos(angle)
    return df.drop(columns=["period"])
