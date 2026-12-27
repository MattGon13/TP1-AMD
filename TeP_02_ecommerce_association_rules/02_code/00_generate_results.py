from pathlib import Path
import sys
import duckdb
import pandas as pd
import numpy as np
from mlxtend.preprocessing import TransactionEncoder
from mlxtend.frequent_patterns import fpgrowth
from mlxtend.frequent_patterns import association_rules

PROJECT_DIR = Path(__file__).resolve().parent.parent # TeP_02_ecommerce_association_rules
INPUT_FILE = PROJECT_DIR / "01_input" / "_mLDm_00_ecommerce_data.csv"
OUTPUT_DIR = PROJECT_DIR / "03_output"

MAX_ITEMSET_SIZE = 3

MIN_CONFIDENCE = 0.10
MAX_CONFIDENCE = 0.90
CONFIDENCE_STEP = 0.05

MIN_SUPPORT = 0.002
MAX_SUPPORT = 0.040
SUPPORT_STEP = 0.002

assert len(sys.argv) != 1, "MaxR tem de ser dado!"
maxR = int(sys.argv[1]) #número máximo de regras
assert maxR > 0, "MaxR tem de ser maior que 0!" 

# pode ajudar o stor a perceber os parametros que foram usados sem verificar o código
print(f"""
Paramêtros a serem usados:
    maxR = {maxR}
    min_confidence = {MIN_CONFIDENCE}
    max_confidence = {MAX_CONFIDENCE}
    confidence_step = {CONFIDENCE_STEP}
    min_support = {MIN_SUPPORT}
    max_support = {MAX_SUPPORT}
    support_step = {SUPPORT_STEP}
""")

#Criar a tabela de eventos
db = duckdb.connect(":memory:")
db.execute("""
CREATE TABLE event AS
SELECT
    TRIM(product_gui) AS product_gui,
    TRIM(user_gui) AS user_gui
FROM read_csv(?, header = TRUE, delim = ',', all_varchar = TRUE);
""", [str(INPUT_FILE)])

#### Problema: Que produtos são vistos pelos mesmos utilizadores registados?

#Criar view que mostra eventos de vizualização de produtos por parte de utilizadores registados
db.sql("""
CREATE OR REPLACE VIEW product_event AS
SELECT
  user_gui AS tid,
  SPLIT_PART(product_gui, '*', 2) AS pid,
FROM event
WHERE product_gui LIKE 'display.product*%'
  AND SPLIT_PART(product_gui, '*', 2) <> ''
  AND user_gui <> '' ;
""")

#Selecionar eventos com utilizador autenticado e produto distintos
transaction_items = db.sql("""
SELECT DISTINCT tid, pid
FROM product_event
ORDER BY tid, pid;
""").df()

transactions = transaction_items.groupby("tid")["pid"].agg(list).tolist()

print(f"Número de transações: {len(transactions)}")

#Criar matriz que mostra que produtos estão associados a cada utilizador registado
encoder = TransactionEncoder()
encoded = encoder.fit_transform(transactions, sparse=True)
matrix = pd.DataFrame.sparse.from_spmatrix(
  encoded,
  columns=encoder.columns_
)

# print(matrix.head())
print(f"Número de produtos: {len(matrix.columns)}")

# max values não estavam a ser incluídos no range, por isso foi adicionado o step/2
confidence_values = np.round(np.arange(MIN_CONFIDENCE, MAX_CONFIDENCE + CONFIDENCE_STEP / 2, CONFIDENCE_STEP), 4)
support_values = np.round(np.arange(MIN_SUPPORT, MAX_SUPPORT + SUPPORT_STEP / 2, SUPPORT_STEP), 4)

print(f"Combinações sup * conf ({len(support_values)} * {len(confidence_values)}): {len(confidence_values) * len(support_values)}")

mean_confidence = (MAX_CONFIDENCE + MIN_CONFIDENCE) / 2
mean_support = (MAX_SUPPORT + MIN_SUPPORT) / 2

#Produtos mais frequentemente associados
itemsets = fpgrowth(
  matrix,
  min_support=MIN_SUPPORT,
  use_colnames=True,
  max_len=MAX_ITEMSET_SIZE
)

# print(itemsets)
print(f"\nNúmero de itemsets gerados: {len(itemsets)}")

#Criar regras de associação
rules = association_rules(
  itemsets,
  metric="confidence",
  min_threshold=MIN_CONFIDENCE
)

rules = rules.sort_values(["support", "confidence"], ascending=False)

# print(rules)
print(f"Número de regras geradas: {len(rules)}")

# tecnicamente deviamos chamar isto de "valid_combinations" ou algo assim
valid_rules = []
for confidence in confidence_values:
    for support in support_values:
        matched = rules[(rules['support'] >= support) & (rules['confidence'] >= confidence)]
        num_matched = len(matched)
        if 1 <= num_matched <= maxR:
            if support > mean_support and confidence > mean_confidence:
                quadrant = "q1_high_support_high_confidence"
            elif support <= mean_support and confidence > mean_confidence:
                quadrant = "q2_low_support_high_confidence"
            elif support < mean_support and confidence <= mean_confidence:
                quadrant = "q3_low_support_low_confidence"
            else:
                quadrant = "q4_high_support_low_confidence"

            valid_rules.append({
                'min_support': support,
                'min_confidence': confidence,
                'num_rules': num_matched,
                'quadrant': quadrant
            })
            
valid_rules_df = pd.DataFrame(
    valid_rules,
    
    # necessário para garantir que o ficheiro existe com a linha de colunas mesmo que vazio 
    # (requiro pelo enunciado)
    columns=["min_support", "min_confidence", "num_rules", "quadrant"]
    )
valid_rules_df.to_csv(OUTPUT_DIR / "support_confidence.csv", index=False)

print("\nsupport_confidence.csv criado")
print(f"Número de combinações válidas escritas: {len(valid_rules_df)}")

print("\nCombinações selecionadas para cada quadrante:")
selected_pairs = []
if not valid_rules_df.empty:
    valid_rules_df["score"] = (
        (valid_rules_df["min_support"] - MIN_SUPPORT) / (MAX_SUPPORT - MIN_SUPPORT)
        + (valid_rules_df["min_confidence"] - MIN_CONFIDENCE) / (MAX_CONFIDENCE - MIN_CONFIDENCE)
    )
    for q, group in valid_rules_df.groupby("quadrant"):
        best = group.sort_values(["score", "min_support", "min_confidence"], ascending=False).iloc[0]
        print(f"\n- Quadrante: {q}")
        print("  min_support: ", best["min_support"])
        print("  min_confidence: ", best["min_confidence"])
        print("  num_rules: ", best["num_rules"])
        selected_pairs.append(best)
        
selected_df = pd.DataFrame(selected_pairs)

rule_rows = []
for _, row in selected_df.iterrows():
    s, c, q = row["min_support"], row["min_confidence"], row["quadrant"]
    matched = rules[(rules["support"] >= s) & (rules["confidence"] >= c)]
    for _, r in matched.iterrows():
        rule_rows.append({
            "quadrant": q,
            "min_support": s,
            "min_confidence": c,
            "antecedents": ", ".join(sorted(r["antecedents"])),
            "consequents": ", ".join(sorted(r["consequents"])),
            "support": round(r["support"], 6),
            "confidence": round(r["confidence"], 6),
            "lift": round(r["lift"], 6),
        })
        
rules_out = pd.DataFrame(
    rule_rows,
    columns=["quadrant", "min_support", "min_confidence", "antecedents", "consequents", "support", "confidence", "lift"]
    )
rules_out.to_csv(OUTPUT_DIR / "selected_rules.csv", index=False)

## Plotting
import matplotlib.pyplot as plt

fig, ax = plt.subplots(figsize=(8, 6))
ax.set_xlim(MIN_SUPPORT - SUPPORT_STEP * 0.5, MAX_SUPPORT + SUPPORT_STEP * 0.5)
ax.set_ylim(MIN_CONFIDENCE - CONFIDENCE_STEP * 0.5, MAX_CONFIDENCE + CONFIDENCE_STEP * 0.5)

# Divisores de quadrantes
ax.axvline(mean_support, color="gray", linestyle="--", linewidth=1)
ax.axhline(mean_confidence, color="gray", linestyle="--", linewidth=1)

# Pares admissíveis (support, confidence)
if not valid_rules_df.empty:
    ax.scatter(valid_rules_df["min_support"], valid_rules_df["min_confidence"], c="steelblue", label="Admissible pairs", s=60)

# Pares representativos selecionados (support, confidence)
if not selected_df.empty:
    ax.scatter(
        selected_df["min_support"], selected_df["min_confidence"],
        c="crimson", marker="*", s=200, zorder=5, label="Selected pairs"
    )
    for _, row in selected_df.iterrows():
        ax.annotate(
            f"{row['quadrant'][:2]} ({int(row['num_rules'])})",
            (row["min_support"], row["min_confidence"]),
            textcoords="offset points", xytext=(6, 6), fontsize=9
        )

ax.set_title(f"Support-Confidence Search Space (maxR = {maxR})")
ax.set_xlabel("Minimum Support")
ax.set_ylabel("Minimum Confidence")
ax.legend()
ax.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(OUTPUT_DIR / "support_confidence.png", dpi=150)
plt.close()