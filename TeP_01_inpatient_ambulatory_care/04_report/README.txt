================================================================================
ISEL | DEI | AMD / MLDM
TeP_01 — Previsão de Internamento e Ambulatório
Guia de Reprodutibilidade e Execução (04_report/README.txt)
================================================================================

Todos os ficheiros em 03_output/ são totalmente reprodutíveis a partir de
01_input/ e 02_code/ sem operações manuais não documentadas.

--------------------------------------------------------------------------------
1. Requisitos de Ambiente e Dependências
--------------------------------------------------------------------------------
- Python: 3.12+ (desenvolvido e executado em Python 3.14 no ambiente __venv)
- Pacotes Python necessários:
    * duckdb (com extensão PostgreSQL: postgres_scanner / postgres_execute)
    * pandas
    * numpy
    * scikit-learn
    * joblib
    * jupyter / ipykernel (para execução dos notebooks .ipynb)
- Motor de contentores e PostgreSQL:
    * Podman (predefinido em 02_code/_mLDm_00_sns_db_boot.py) ou Docker
    * Contentor PostgreSQL em execução com o nome "mldm_postgres" (codificação
      UTF-8), base de dados "mldm_tep" e utilizador "mldm"

--------------------------------------------------------------------------------
2. Inicialização e Preparação da Base de Dados
--------------------------------------------------------------------------------
Garanta que o contentor PostgreSQL ("mldm_postgres") está em execução e, em
seguida, inicialize o esquema relacional e as tabelas de referência:

    cd 02_code
    python3 _mLDm_00_sns_db_boot.py

Este script executa:
  - 01_input/_mLDm_01_sns_schema.sql   (cria region, institution, diagnosis,
                                       inpatient_level, source_record)
  - 01_input/_mLDm_02_sns_data_db.sql  (carrega os dados de referência oficiais)

Nota: Os notebooks 00_sns_selected_solutions.ipynb e
01_sns_build_modelling_datasets.ipynb também invocam automaticamente o script
_mLDm_00_sns_db_boot.py na primeira célula de código para garantir um estado
limpo da base de dados.

--------------------------------------------------------------------------------
3. Ordem de Execução (Preparação de Dados, Treino e Geração de Resultados)
--------------------------------------------------------------------------------
Execute os notebooks e scripts pela seguinte ordem, utilizando o ambiente
Python do projeto (diretório de trabalho: 02_code/):

  Passo 1 — Referência Concluída das Soluções Selecionadas (Dataset A)
    Notebook:   02_code/00_sns_selected_solutions.ipynb
    Finalidade: Versão completa do notebook fornecido com todas as tarefas
                TODO resolvidas (staging do Dataset A, verificação de
                referências, consolidação, validação de targets e discussão
                sobre valores extremos de dias de internamento).

  Passo 2 — Integração, Consolidação e Construção dos Datasets (A + B)
    Notebook:   02_code/01_sns_build_modelling_datasets.ipynb
    Finalidade:
      * Carrega em staging o Dataset A (01_input/_mLDm_00_sns_data_A.csv) e o
        Dataset B (01_input/_mLDm_00_sns_data_B.csv), reconcilia discrepâncias
        com as tabelas de referência e regista as correções em
        03_output/sns_integration_check.csv.
      * Integra A + B (UNION ALL) na tabela PostgreSQL source_record, consolida
        unidades de observação repetidas segundo a regra worst-case (DESC) e
        calcula as análises R03 (contagens e targets de A vs. B) e R04 (impacto
        da consolidação worst-case vs. best-case ASC).
      * Exporta o analytical-dataset e os três modelling-datasets para
        03_output/.

  Passo 3 — Treino, Avaliação, Seleção e Persistência de Modelos
    Notebook:   02_code/models_train_test.ipynb
    Módulos auxiliares (importados automaticamente de 02_code/):
      * 02_code/oneRClassifier.py     (OneRClassifier com DuckDB PIVOT)
      * 02_code/period_transformer.py (transformador PeriodFeatureExtractor)
    Finalidade:
      * Carrega os três modelling-datasets a partir de 03_output/.
      * Caracteriza as partições temporais em janela expansiva (2021 -> 2022
        até 2021-2025 -> 2026) (R07).
      * Avalia modelos baseline, OneRClassifier (R06), Decision Trees, kNN e
        Random Forests em todos os folds temporais (R08, R09), bem como a
        comparação controlada de representações de atributos (R05).
      * Volta a treinar o modelo selecionado para cada problema com 100% dos
        dados consolidados (A + B) e guarda os três pipelines finais em
        03_output/sns_deployed_models.joblib.

--------------------------------------------------------------------------------
4. Execução Autónoma da Aplicação de Previsão (02_deployed_predictors.py)
--------------------------------------------------------------------------------
Execute a aplicação autónoma de previsão a partir da raiz do projeto ou de
02_code/, sem novo treino nem execução de notebooks:

    python3 02_code/02_deployed_predictors.py

O que executa:
  1. Carrega os pipelines persistidos em 03_output/sns_deployed_models.joblib.
  2. Carrega e valida 01_input/_mLDm_00_sns_data_C.csv (verifica colunas
     obrigatórias, ausência de ficheiro vazio, ausência de nulos e datas
     period válidas).
  3. Verifica a existência de categorias não vistas face aos encoders ajustados.
  4. Prevê inpatient_level, num_inpatient_day e has_death sem retreino,
     preservando o número original de registos e a ordem de colunas e linhas.
  5. Guarda as previsões em 03_output/_mLDm_00_sns_data_C_prediction.csv.
  6. Executa um teste sintético com valores fora do vocabulário para confirmar
     o comportamento de fallback perante institution, diagnosis, age_group,
     sex e period não vistos.

--------------------------------------------------------------------------------
5. Principais Ficheiros Gerados (03_output/)
--------------------------------------------------------------------------------
Incluídos no ZIP de submissão:
  - 03_output/sns_integration_check.csv
      Registo documentado das correções aplicadas entre origem e referência.
  - 03_output/sns_deployed_models.joblib
      Modelos finais persistidos (pré-processamento + estimadores) para
      inpatient_level, num_inpatient_day e has_death.
  - 03_output/_mLDm_00_sns_data_C_prediction.csv
      Previsões autónomas para o Dataset C, preservando os 5 atributos de
      entrada seguidos de inpatient_level, num_inpatient_day e has_death.

Necessários localmente (excluídos do ZIP de submissão):
  - 03_output/sns_analytical_dataset.csv
      Analytical-dataset consolidado (Datasets A + B, 1 linha por unidade de
      observação).
  - 03_output/sns_modelling_dataset_inpatient_level.csv
  - 03_output/sns_modelling_dataset_inpatient_days.csv
  - 03_output/sns_modelling_dataset_has_death.csv
      Modelling-datasets específicos por target, derivados de
      sns_analytical_dataset.csv.

--------------------------------------------------------------------------------
6. Empacotamento para Submissão
--------------------------------------------------------------------------------
Para validar os artefactos e gerar o ficheiro ZIP de submissão (grupo NN):

    cd 02_code
    python3 _mLDm_xx_build_submission_zip_rev01.py NN

Os resultados da verificação são registados em 04_report/submission_check.txt
e o ficheiro ZIP é criado na pasta superior mLDm_MoP_workspace.
================================================================================
