# Detecção de drones e aves em imagens via Processamento Digital de Imagens

**Integrantes**

Cassiano Silveira, Luis Gustavo Ribeiro e Pedro Henrique Coelho
#
**Problemas Investigados**

Áreas com espaço aéreo restrito precisam constantemente verificar quais objetos voadores estão presentes no ambiente, e os falsos alarmes são bem comuns, pois há um certo desafio em diferenciar animais, aves no geral com raras exceções, de objetos mecânicos que requerem autorizações para atuarem nesses espaços. Em longas distâncias suas silhuetas podem ser bem similares, além de sombras e iluminação que dificultam ainda mais a identificação em imagens do céu.
#
**Contexto de Aplicação**

O projeto é aplicado no monitoramento do espaço aéreo, aplicado em áreas como aeroportos, parques de conservação ambiental, sedes governamentais, e entre outras onde a detecção de drones é uma ação crítica, mas que não deve alarmar a movimentação natural de aves.
#
**Objetivo Geral**

Desenvolver um pipeline de PDI com técnicas para segmentar os elementos presentes em imagens do céu, extrair descritores geométricos de forma e classificar objetos em drone ou ave, trazendo a quantidade total visualizada de cada um deles e os demarcando visualmente na imagem.
#
**Visão Resumida da Solução**

A imagem passa por:

1. Redimensionamento proporcional, conversão para escala de cinza e suavização com filtro gaussiano 5 × 5.
2. Segmentação morfológica Black-Hat, limiarização, fechamento 7 × 7 e abertura 3 × 3.
3. Identificação de componentes conectados com filtro de área/contraste e cálculo de descritores geométricos.
4. Classificação em `drone` ou `bird`.
5. Contagem por classe, demarcação visual na imagem e exportação de evidências rastreáveis em CSV/JSON.


```mermaid
flowchart LR
    A[Imagem de entrada]
    --> B[1. Pré-processamento]
    --> C[2. Segmentação Black-Hat]
    --> D[3. Representação / descritores]
    --> E[4. Classificação Regra / k-NN]
    --> F[5. Contagem e Demarcação]
```
#
**Conjunto de Imagens**

O projeto usa o conjunto de 15 imagens (disponíveis em: `./images/input`) com características e quantidades de elementos variadas como:

- Fundos de céu com cores diferentes
- Diferentes ângulos
- Diferentes quantidades de aves
- Presença de drone e ave
- Ausência de drone e ave
- Presença apenas do drone
- Presença apenas da ave

As imagens foram retiradas de diferentes fontes (inventário individual verificado em [`data/image_inventory.csv`](./data/image_inventory.csv)):

Dataset com imagens de drone (Kaggle)

- Nome do dataset: Accurate drone shapes/segmentation
- Autor: metavision
- Fonte original: [Kaggle](https://www.kaggle.com/datasets/metavision/accurate-drone-shapessegmentation)
- Licença: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
- Modificações: Seleção de amostras e recortes conforme registrado no inventário.

Dataset com imagens de pássaros (Kaggle)

- Nome do dataset: Accurate birds shapes/segmentation
- Autor: metavision
- Fonte original: [Kaggle](https://www.kaggle.com/datasets/metavision/accurate-birds-shapessegmentation)
- Licença: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
- Modificações: Seleção de amostras e recortes conforme registrado no inventário.

Algumas imagens foram retiradas de [Pexels](https://www.pexels.com) sob a [Licença Pexels](https://www.pexels.com/pt-br/licenca/).
#

**Objetivo, recorte final e entradas/saídas**

O projeto investiga como segmentar objetos em imagens estáticas de céu e até que ponto descritores geométricos conseguem diferenciar aves e drones. Atendendo ao parecer M2 → M3, o recorte final foca em imagens estáticas diurnas de céu (principalmente cenas com um objeto principal e extensão exploratória para bandos/cenas multi-objeto), sem prometer detecção robusta sob qualquer condição de nuvens ou iluminação.

A entrada é uma imagem JPEG em `images/input/`; a saída final da M3 produz imagens demarcadas (`results/m3_annotated/`), contagem por classe, tabelas de métricas e o arquivo por objeto (`results/m3_object_evaluation.csv`) com identificação, rótulo real, IoU de localização e predição `bird`/`drone`.

**Estágio atual do projeto**

**M3-A concluída (evolução longitudinal M1 → M2 → M3):**
- **M1:** proposta do problema, arquitetura preliminar e organização das 15 imagens (`docs/proposta.md`).
- **M2:** segmentação Otsu/Adaptativo (`src/run_experiment.py`), ferramenta de anotação e medição (`src/measure_objects.py`), piloto em 2 imagens e 17 testes (`docs/relatorioM2.md`).
- **M3:** consolidação das anotações de referência nas 15 imagens (`data/object_annotations.csv`, 43 objetos) e do inventário (`data/image_inventory.csv`), medição completa via `measure_objects.py --analyze` (`results/measurement_summary.md`), pipeline integrado construído sobre a base da M2 (`src/pipeline_m3.py` reutilizando `src/run_experiment.py`), ablação de localização, classificação separada (regra geométrica × k-NN em LOIO-CV), 24 testes automatizados e relatório final (`docs/relatorio_final.md` / `docs/relatorio_m3.md`).
#

**Organização do Repositório**

O repositório está organizado no esquema:

```text
projeto-aplicado-longitudinal/
├── README.md
├── requirements.txt
├── src/
│   ├── measure_objects.py          
│   ├── run_experiment.py          
│   └── pipeline_m3.py              
├── docs/
│   ├── proposta.md                 
│   ├── relatorioM2.md              
│   ├── relatorio_final.md          
│   └── relatorio_m3.md             
├── data/
│   ├── image_inventory.csv          
│   ├── pilot_annotations.csv       
│   └── object_annotations.csv     
├── results/
│   ├── object_measurements.csv     
│   ├── measurement_summary.md      
│   ├── segmentation_comparison.jpg 
│   ├── segmentation_comparison.csv
│   ├── segmented_components.csv
│   ├── segmentation_experiment.md
│   ├── masks/                      
│   ├── m3_object_evaluation.csv    
│   ├── m3_detection_metrics.csv    
│   ├── m3_classification_metrics.csv 
│   ├── m3_counting_metrics.csv     
│   ├── m3_predictions.csv          
│   ├── m3_summary.json             
│   ├── m3_detection_comparison.jpg 
│   ├── m3_success_failure.jpg      
│   └── m3_annotated/               
├── tests/
│   ├── test_run_experiment.py      
│   └── test_pipeline_m3.py         
├── images/
│   └── input/
│       ├── HighResolution/
│       └── LowResolution/
└── .gitignore
```
#

**Tecnologias e dependências verificadas**

- Python 3.10+ / 3.12
- OpenCV (`opencv-python`)
- NumPy (`numpy`)

**Instalação**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

**Reprodução do pipeline e avaliação final (M3)**

Para executar um exemplo mínimo (entrada → imagem demarcada + JSON em `results/single_run/`):

```bash
.venv/bin/python src/pipeline_m3.py --image "images/input/HighResolution/Drone e Aves 2.jpg"
```

Para reproduzir ablação Otsu × Adaptativo × Black-Hat, classificação LOIO-CV, contagem, CSVs e figuras, gerar o resumo de medidas das caixas anotadas e rodar os 24 testes automatizados:

```bash
.venv/bin/python src/measure_objects.py --analyze
.venv/bin/python src/pipeline_m3.py
.venv/bin/python -m unittest discover -s tests -v
```

**Experimento reproduzível da M2 (preservado)**

```bash
.venv/bin/python src/run_experiment.py --annotations data/pilot_annotations.csv
```

**Resumo dos Resultados Consolidados (M3)**

| Etapa / Configuração | Métrica | Resultado |
|---|---|---:|
| Localização — Baseline M2 (`m2_otsu`) | F1 (IoU ≥ 0,3) | 0,1023 (P=0,055 / R=0,721) |
| Localização — Baseline M2 (`m2_adaptive`) | F1 (IoU ≥ 0,3) | 0,0434 (P=0,022 / R=0,977) |
| Localização — Ablação (`m3_blackhat_raw`) | F1 (IoU ≥ 0,3) | 0,5909 (P=0,438 / R=0,907) |
| Localização — Solução Final (`m3_final`) | F1 (IoU ≥ 0,3) | 0,8387 (P=0,780 / R=0,907) |
| Classificação — Regra geométrica (baseline) | Macro-F1 (LOIO-CV, N=39) | 0,6076 (Acurácia=87,2%) |
| Classificação — k-NN descritores (`k=3`) | Macro-F1 (LOIO-CV, N=39) | 0,6069 (Recall drone=60,0%) |
| Contagem total nas 15 imagens | MAE total | 0,47 objetos/imagem |

Os resultados demonstram ganho expressivo na localização com o realce morfológico Black-Hat frente aos baselines da M2, mas também evidenciam de forma honesta que descritores geométricos 2D isolados em imagens estáticas são insuficientes para separar com alta precisão aves e drones pequenos ou sob mudança de pose.

**Dados**

O conjunto atual tem 15 imagens, com 43 objetos anotados em [`data/object_annotations.csv`](./data/object_annotations.csv) (34 aves, 9 drones e 1 controle negativo sem objetos) e proveniência/licenças registradas em [`data/image_inventory.csv`](./data/image_inventory.csv).

**Documentação, evidências e vídeos**

- [Relatório Final M3-A (enunciado e parecer M2 → M3)](./docs/relatorio_final.md) (cópia sincronizada em [`docs/relatorio_m3.md`](./docs/relatorio_m3.md))
- [Relatório intermediário M2](./docs/relatorioM2.md)
- [Proposta inicial M1 e plano M2 → M3](./docs/proposta.md)
- [Resumo de dimensões dos objetos anotados (`measure_objects.py`)](./results/measurement_summary.md)
- [Evidência por objeto M3 (ID, classe real, IoU e predições)](./results/m3_object_evaluation.csv)
- [Figura comparativa M2 × M3](./results/m3_detection_comparison.jpg) e [Painel de sucessos e casos difíceis](./results/m3_success_failure.jpg)
- [Relatório experimental da M2](./results/segmentation_experiment.md) e [Figura comparativa M2](./results/segmentation_comparison.jpg)
- [Inventário de imagens e proveniência](./data/image_inventory.csv)
- Vídeo M1: [Detecção de drones e aves em imagens via PDI](https://youtu.be/x-ZY_v2nNL8?si=anc7oI2MPPl8rBiv)
- Vídeo M2: [M2 - Detecção de drones e aves em imagens via PDI](https://www.youtube.com/watch?v=g6J0GJzs50w)

**Declaração de uso de IA generativa**

Foi utilizado assistente de IA generativa Copilot SDK e Geminicomo apoio na refatoração do pipeline, elaboração de testes automatizados e estruturação da documentação em Markdown. Todo o código foi executado, verificado pelos 24 testes unitários/de integração e conferido contra as saídas numéricas e visuais em `results/`. A declaração completa e os limites de uso estão em [`docs/relatorio_final.md`](./docs/relatorio_final.md).
