from pathlib import Path
import sys
import duckdb
import pandas as pd
import numpy as np
from mlxtend.preprocessing import TransactionEncoder
from mlxtend.frequent_patterns import fpgrowth
from mlxtend.frequent_patterns import association_rules


assert sys.prefix != sys.base_prefix, "PTS | select the virtual environment"

assert len(sys.argv) != 1, "MaxR tem de ser dado!"
maxR = sys.argv[1] #número máximo de regras

output_dir = Path("../03_output").resolve()
input_file = output_dir / "_mLDm_00_ecommerce_sample_clean.csv"
basket_file = output_dir / "_mLDm_00_ecommerce_sample_basket.csv" #TODO: trocar para dataset normal

assert input_file.is_file(), "PTS | run _mLDm_01_clean_dataset.py first"

#Criar a tabela de eventos
db = duckdb.connect(":memory:")
db.execute("""
CREATE TABLE event AS
SELECT *
FROM read_csv(?, header = TRUE, delim = ',', all_varchar = TRUE);
""", [str(input_file)])


#Problema: Que produtos são vistos pelos mesmos utilizadores registados?

#Criar view que mostra eventos de vizualização de produtos por parte de utilizadores registados
db.sql("""
CREATE OR REPLACE VIEW product_event AS
SELECT
  user_gui AS uid,
  SPLIT_PART(product_gui, '*', 2) AS pid,
  product_gui
FROM event
WHERE product_gui LIKE 'display.product*%'
  AND SPLIT_PART(product_gui, '*', 2) <> ''
  AND user_gui <> '' ;
""")

#Selecionar eventos com utilizador autenticado e produto distintos
transaction_items = db.sql("""
SELECT DISTINCT uid, pid
FROM product_event
ORDER BY uid, pid;
""").df()

# print(transaction_items)

transaction_items.to_csv(basket_file, index=False)


basket = pd.read_csv(basket_file, dtype=str)
transactions = basket.groupby("uid")["pid"].agg(list).tolist()

#Criar matriz que mostra que produtos estão associados a cada utilizador registado
encoder = TransactionEncoder()
encoded = encoder.fit_transform(transactions, sparse=True)
matrix = pd.DataFrame.sparse.from_spmatrix(
  encoded,
  columns=encoder.columns_
)

print(f"PTS | matrix shape: {matrix.shape}")
print(matrix.head())


MAX_ITEMSET_SIZE = 3 

MIN_CONFIDENCE = 0.4
MAX_CONFIDENCE = 0.6
CONFIDENCE_STEP = 0.02

MIN_SUPPORT = 0.06
MAX_SUPPORT = 0.4
SUPPORT_STEP = 0.02

confidence_values = np.arange(MIN_CONFIDENCE, MAX_CONFIDENCE, CONFIDENCE_STEP)
support_values = np.arange(MIN_SUPPORT, MAX_SUPPORT, SUPPORT_STEP)

mean_confidence = (MAX_CONFIDENCE + MIN_CONFIDENCE) / len(confidence_values) 
mean_support = (MAX_SUPPORT + MIN_SUPPORT) / len(support_values) 

#Produtos mais frequentemente associados 
itemsets = fpgrowth(
  matrix,
  min_support=MIN_SUPPORT,
  use_colnames=True,
  max_len=MAX_ITEMSET_SIZE
)

print(f"PTS | frequent itemsets: {len(itemsets)}")
print(itemsets)

#Criar regras de associação
rules = association_rules(
  itemsets,
  metric="confidence",
  min_threshold=MIN_CONFIDENCE
)

rules = rules.sort_values(["support", "confidence"], ascending=False)

print(f"PTS | association rules: {len(rules)}")
print(rules)

valid_rules = []

for confidence in confidence_values:
    for support in support_values:
        matched = rules[(rules['support'] >= support) & (rules['confidence'] >= confidence)]
        num_matched = len(matched)
        if 1 <= num_matched <= maxR:
            if support > mean_support and confidence > mean_confidence:
                quadrante = "q1_high_support_high_confidence"

            elif support <= mean_support and confidence > mean_confidence:
                quadrante = "q2_low_support_high_confidence"

            elif support < mean_support and confidence <= mean_confidence:
                quadrante = "q3_low_support_low_confidence"

            else:
                quadrante = "q4_high_support_low_confidence"
        
        valid_rules.append({
            ''
        })
