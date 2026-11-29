# Relatório Final — Projeto Longitudinal (M3-A)
## Detecção, Classificação e Contagem de Drones e Aves em Imagens de Céu via PDI

**Integrantes:** Pedro Henrique Coelho; Cassiano Silveira; Luis Gustavo Ribeiro

---

## 1. Problema, contexto, objetivos e escopo final

Áreas com espaço aéreo restrito — como aeroportos, parques de conservação ambiental e sedes governamentais — precisam identificar a presença de drones não autorizados sem gerar falsos alarmes com a movimentação natural de aves. Em imagens estáticas do céu, a diferenciação é desafiadora devido a variações de iluminação, nuvens com alto contraste, baixa resolução de objetos distantes e semelhança entre silhuetas.

### Recorte final e atendimento ao feedback da M2

Atendendo diretamente às prioridades do parecer M2 → M3, o recorte final é delimitado de forma realista:
- **Entrada prevista:** imagens estáticas de céu (diurnas, sem fundo urbano/florestal dominante), com foco principal em cenas de um objeto principal e extensão exploratória para cenas multi-objeto/bandos presentes no conjunto original.
- **Limitação de escopo explícita:** o sistema não promete detecção robusta em qualquer condição de céu (nuvens densas com sombras abruptas, baixa iluminação ou objetos com poucos pixels degradam tanto a localização quanto a classificação).
- **Saída verificável:** caixas delimitadoras localizadas, classificação por objeto (`bird` ou `drone`), contagem por classe, demarcação visual em imagem e tabela CSV rastreável por objeto (`results/m3_object_evaluation.csv`).

---

## 2. Fundamentação e fontes

O pipeline utiliza operações clássicas de Processamento Digital de Imagens (OpenCV e NumPy):
- **Suavização Gaussiana (5×5):** atenuação de ruído de alta frequência.
- **Transformação Morfológica Black-Hat:** $BH(I) = (I \bullet B) - I$, que suprime gradientes lentos de céu e nuvens e realça silhuetas escuras compactas.
- **Morfologia binária (fechamento 7×7 e abertura 3×3):** reconexão de fragmentos (hélices/asas) e remoção de ruído pontual.
- **Componentes conectados (conectividade 8) e descritores de forma:** área (`area_px`), razão de aspecto (`aspect_ratio`), extensão (`extent`), perímetro, circularidade ($4\pi A / P^2$), solidez ($A / A_{\text{hull}}$), excentricidade (momentos centrais de 2ª ordem) e 1º momento de Hu em escala logarítmica.
- **Classificação interpretável:** comparação controlada entre regra geométrica fixa (`rule_baseline`) e classificador k-NN padronizado por z-score (`knn_descriptors`, implementado em NumPy puro).

**Fontes das imagens:** datasets *Accurate drone shapes/segmentation* e *Accurate birds shapes/segmentation* (autor `metavision`, Kaggle, licença CC BY 4.0) e fotografias de céu do Pexels (Licença Pexels), detalhadas individualmente em [`data/image_inventory.csv`](../data/image_inventory.csv).

---

## 3. Dados, referências e protocolo de avaliação

- **Conjunto avaliado:** 15 imagens JPEG em `images/input/` (4 em `HighResolution/` e 11 em `LowResolution/`), com origem, licença e condições de captura consolidadas em `data/image_inventory.csv`.
- **Referência independente (`data/object_annotations.csv`):** todas as 15 imagens revisadas, totalizando 43 caixas de referência, incluindo o controle negativo `LowResolution/Nada 1.jpg` (0 objetos).
- **Caracterização dimensional via script original da M2 (`src/measure_objects.py --analyze`):** gerou `results/object_measurements.csv` e `results/measurement_summary.md`, indicando para aves (N=34) mediana de 24 × 29 px (área da caixa 497 px², razão de aspecto 0,954) e para drones (N=9) mediana de 51 × 34 px (área da caixa 1734 px², razão de aspecto 1,364).
- **Separação estrita entre localização e classificação (conforme feedback M2 → M3):**
  1. **Localização (detecção):** avaliada contra as 43 caixas de referência por pareamento guloso 1-para-1 com IoU ≥ 0,3 (precisão, recall e F1). Não se confunde fração de pixels da máscara com acerto de localização.
  2. **Classificação (`bird` vs. `drone`):** avaliada separadamente apenas sobre as 39 regiões corretamente localizadas pelo pipeline M3, com validação cruzada Leave-One-Image-Out (LOIO-CV). Em cada dobra, a normalização z-score e a base do k-NN usam apenas objetos de outras imagens, evitando vazamento de dados.
  3. **Caráter exploratório:** devido ao tamanho reduzido do conjunto e ao desbalanceamento entre classes, a avaliação é explicitamente exploratória e não comprova generalização em cenários não vistos.

---

## 4. Pipeline final e organização da implementação

```text
Imagem RGB -> Redimensionamento (máx. 1280 px) -> Cinza + Gaussiano 5x5
-> Black-Hat (elipse 51x51) -> Limiarização (T=50) -> Fechamento (7x7) + Abertura (3x3)
-> Componentes Conectados (área >= 12, contraste máximo >= 70, exclusão de marca d'água)
-> Descritores Geométricos (área, razão de aspecto, circularidade, solidez, excentricidade, Hu1, extent)
-> Classificação (regra geométrica vs. k-NN padronizado)
-> Contagem por classe + Demarcação visual + CSV de evidência por objeto
```

- `src/pipeline_m3.py`: pipeline integrado final construído diretamente sobre a base da M2 (importa e reutiliza `resize_for_processing` e `threshold_image` de `src/run_experiment.py` nos baselines e no pré-processamento).
- `src/run_experiment.py` e `src/measure_objects.py`: preservados da M2 para rastreabilidade longitudinal.
- `tests/test_pipeline_m3.py` e `tests/test_run_experiment.py`: suíte de 24 testes automatizados (todos aprovados).

---

## 5. Justificativa das decisões e parâmetros

- **Escala máxima 1280 px:** padroniza imagens de 6000×4000 px e 504×187 px sem ampliar imagens pequenas (~119 ms/imagem em CPU).
- **Black-Hat 51×51:** substitui a limiarização direta da M2 (onde Otsu segmentava nuvens inteiras e o adaptativo explodia em falsos positivos nas bordas de nuvens).
- **Fechamento 7×7 + filtro de contraste ≥ 70:** une contornos fragmentados (rotores/asas) e filtra variações suaves de nuvens.
- **Exclusão de marca d'água (`x < 100, y < 25`):** evita falsos positivos no texto `metavision.zone` dos frames do Kaggle.

---

## 6. Baseline, comparação/ablação e procedimento experimental

### Experimento 1 — Comparação Otsu × Adaptativo × Ablação M3 (Localização com IoU ≥ 0,3)
1. `m2_otsu` (Baseline M2): Otsu global invertido + abertura 3×3.
2. `m2_adaptive` (Baseline M2): Adaptativo Gaussiano (31×31, C=5) + abertura 3×3.
3. `m3_blackhat_raw` (Ablação): Black-Hat 51×51 + limiar 50 + abertura 3×3 (sem fechamento 7×7 e sem filtro de contraste).
4. `m3_final` (Solução final M3): Black-Hat 51×51 + limiar 50 + fechamento 7×7 + abertura 3×3 + filtro de contraste ≥ 70 + área ≥ 12 + exclusão de marca d'água.

### Experimento 2 — Classificação nas regiões localizadas (Regra básica × k-NN, LOIO-CV)
1. `rule_baseline`: regra geométrica fixa (`aspect_ratio >= 1.15` e `eccentricity < 0.88` → `drone`; caso contrário `bird`).
2. `knn_descriptors`: k-NN padronizado (`k=3`, distância euclidiana ponderada pelo inverso da distância) sobre os 7 descritores geométricos.

---

## 7. Resultados quantitativos e qualitativos

### 7.1 Localização (15 imagens, 43 objetos de referência, IoU ≥ 0,3)

| Configuração | Candidatos | TP | FP | FN | Precisão | Recall | F1 | Tempo médio (ms/img) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `m2_otsu` (Baseline M2) | 563 | 31 | 532 | 12 | 0,0551 | 0,7209 | 0,1023 | 125,03 |
| `m2_adaptive` (Baseline M2) | 1891 | 42 | 1849 | 1 | 0,0222 | 0,9767 | 0,0434 | 138,13 |
| `m3_blackhat_raw` (Ablação) | 89 | 39 | 50 | 4 | 0,4382 | 0,9070 | 0,5909 | 110,20 |
| **`m3_final` (Solução M3)** | **50** | **39** | **11** | **4** | **0,7800** | **0,9070** | **0,8387** | **118,93** |

*Hardware/ambiente:* Python 3.10.16, OpenCV 4.9.0, NumPy 1.26.3, Linux x86_64 (CPU), `seed=42`.

### 7.2 Classificação separada (LOIO-CV sobre os 39 objetos localizados)

| Classificador | Acurácia | Macro-F1 | Precisão (Ave) | Recall (Ave) | F1 (Ave) | Precisão (Drone) | Recall (Drone) | F1 (Drone) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `rule_baseline` | 0,8718 | 0,6076 | 0,8919 | 0,9706 | 0,9296 | 0,5000 | 0,2000 | 0,2857 |
| `knn_descriptors` (LOIO-CV) | 0,7436 | 0,6069 | 0,9286 | 0,7647 | 0,8387 | 0,2727 | 0,6000 | 0,3750 |

**Matriz de confusão — `rule_baseline` (N = 39):**
- Real `bird` (34): 33 `bird` | 1 `drone`
- Real `drone` (5): 4 `bird` | 1 `drone`

**Matriz de confusão — `knn_descriptors` (LOIO-CV, N = 39):**
- Real `bird` (34): 26 `bird` | 8 `drone`
- Real `drone` (5): 2 `bird` | 3 `drone`

**Evidência por objeto (requisito do feedback M2 → M3):** o arquivo [`results/m3_object_evaluation.csv`](../results/m3_object_evaluation.csv) registra para cada um dos 39 objetos localizados: `object_id`, `image`, `true_class`, `localization_iou`, `pred_rule`, `pred_knn`, `area_px`, `aspect_ratio`, `circularity` e `solidity`.

### 7.3 Contagem (MAE nas 15 imagens)
- **MAE total de objetos:** **0,47 objetos/imagem**
- **MAE aves:** **1,40** | **MAE drones:** **0,93**

### 7.4 Evidências visuais
- [`results/m3_detection_comparison.jpg`](../results/m3_detection_comparison.jpg): comparativo Entrada | M2 Otsu | M2 Adaptativo | M3 Final.
- [`results/m3_success_failure.jpg`](../results/m3_success_failure.jpg): painel de casos de sucesso e casos difíceis/falhas.
- `results/m3_annotated/`: todas as 15 imagens anotadas com caixas e contagem.

---

## 8. Análise de erros, casos difíceis, limitações e ameaças à validade

Conforme solicitado no feedback, analisam-se explicitamente os casos difíceis:
- **Nuvens com alto contraste (`LowResolution/Drone 2.jpg` e `Drone 3.jpg`):** mesmo com Black-Hat, bordas escuras de nuvens densas geraram falsos positivos (11 FP no total, contra 1849 no adaptativo da M2).
- **Objetos pequenos (`LowResolution/Drone 1.jpg`, `Drone 2.jpg`, `Drone e Ave 1.jpg`):** silhuetas com menos de 30 px de largura perdem detalhes de hélices e asas, reduzindo a separabilidade geométrica.
- **Mudança de pose (`LowResolution/Aves 3.jpg`):** aves fotografadas de perfil horizontal assumem formato alongado semelhante ao de um drone visto de lado, causando 7 falsos positivos da classe `drone` no k-NN.
- **Contornos fragmentados (`LowResolution/Drone 6.jpg`):** hélices separadas do corpo do drone podem gerar um segundo componente adjacente caso o fechamento 7×7 não seja suficiente para uni-las.
- **Ameaças à validade:** conjunto reduzido (15 imagens), forte desbalanceamento (34 aves vs. 9 drones; apenas 5 drones pareados no LOIO-CV) e ausência de imagens noturnas ou com fundo não-céu.

---

## 9. Atendimento aos objetivos, conclusão e melhorias futuras

O fluxo completo exigido foi entregue e validado: entrada → pré-processamento → segmentação Black-Hat → descritores geométricos → classificação (regra × k-NN) → contagem e avaliação crítica. A localização evoluiu expressivamente (F1 = 0,8387, frente a 0,1023 do Otsu e 0,0434 do Adaptativo). Na classificação, os experimentos comprovam honestamente que descritores geométricos 2D isolados são insuficientes para separar aves e drones pequenos com alta precisão (Macro-F1 ≈ 0,61), especialmente sob mudança de pose.

**Melhorias futuras:** (1) usar sequências de vídeo para extrair descritores temporais (frequência de batimento de asas vs. trajetória estável); (2) ampliar e balancear o dataset; (3) testar descritores de textura/frequência ou detectores leves baseados em aprendizado profundo.

---

## 10. Evolução M1 → M2 → M3 e tratamento do feedback

| Etapa | Estado entregue | Feedback tratado |
|---|---|---|
| **M1** | Proposta inicial e 15 imagens sem implementação. | — |
| **M2** | Segmentação Otsu/Adaptativo, descritores, piloto em 2 imagens e 17 testes. | Criação de ferramenta de medição e pipeline executável. |
| **M3** | Pipeline ponta a ponta com Black-Hat, anotações das 15 imagens, inventário completo, CSV por objeto com IoU e predições, regra × k-NN (LOIO-CV), matrizes de confusão, 24 testes e análise de casos difíceis. | **Todas as 5 prioridades do parecer M2 → M3 atendidas:** recorte realista, inventário/anotações completas, separação estrita localização × classificação, CSV com IoU + classe real + predição e análise de casos difíceis. |

---

## 11. Contribuições dos integrantes e uso de IA generativa

| Integrante | Contribuições principais e evidências |
|---|---|
| **Cassiano Silveira** | Implementação do pipeline M3 (pré-processamento, Black-Hat, extração de descritores, k-NN padronizado) e testes automatizados (`src/pipeline_m3.py`, `tests/test_pipeline_m3.py`). |
| **Luis Gustavo Ribeiro** | Consolidação do inventário de origens/licenças e das anotações de referência nas 15 imagens (`data/image_inventory.csv`, `data/object_annotations.csv`) e revisão dos experimentos. |
| **Pedro Henrique Coelho** | Execução das comparações controladas, geração das matrizes de confusão e figuras de sucesso/falha, e redação do relatório final e README (`docs/relatorio_final.md`, `README.md`). |

**Declaração de uso de IA generativa:** Foi utilizada IA generativa (Copilot / Gemini) como apoio na refatoração do código M3, elaboração dos testes unitários e revisão estrutural da documentação em Markdown. Todo o código foi executado, validado pelos 24 testes automatizados e conferido contra as saídas visuais e CSVs em `results/`.

---

## 12. Referências e instruções de reprodução

- Gonzalez, R. C.; Woods, R. E. *Digital Image Processing*. 4th ed. Pearson, 2018.
- OpenCV Documentation — *Morphological Transformations & Structural Analysis and Shape Descriptors*.
- Datasets: [Accurate drone shapes/segmentation (Kaggle)](https://www.kaggle.com/datasets/metavision/accurate-drone-shapessegmentation), [Accurate birds shapes/segmentation (Kaggle)](https://www.kaggle.com/datasets/metavision/accurate-birds-shapessegmentation) e [Pexels](https://www.pexels.com).

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

# Exemplo mínimo (gera imagem anotada + JSON em results/single_run/)
.venv/bin/python src/pipeline_m3.py --image "images/input/HighResolution/Drone e Aves 2.jpg"

# Reprodução completa da avaliação M3 (CSVs, JSON, figuras e imagens anotadas)
.venv/bin/python src/pipeline_m3.py

# Execução dos 24 testes automatizados
.venv/bin/python -m unittest discover -s tests -v
```
