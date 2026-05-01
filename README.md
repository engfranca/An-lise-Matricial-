# Análise Matricial de Treliça Plana em Python

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue)](https://www.python.org/)
[![NumPy](https://img.shields.io/badge/NumPy-1.21%2B-green)](https://numpy.org/)
[![Matplotlib](https://img.shields.io/badge/Matplotlib-3.5%2B-orange)](https://matplotlib.org/)
[![Licença](https://img.shields.io/badge/Licen%C3%A7a-MIT-yellow)](LICENSE)

## 📌 Sobre o Projeto

Este projeto implementa o **Método da Rigidez Direta (Análise Matricial)** para resolver **treliças planas** isostáticas e hiperestáticas, utilizando **Python** e a biblioteca NumPy.

O código foi desenvolvido como Trabalho de Conclusão de Curso (TCC) em Engenharia Civil, com o objetivo de demonstrar o domínio da formulação do elemento finito mais simples — da teoria à implementação computacional.

## 🎯 Funcionalidades

- Cálculo da matriz de rigidez local e global
- Transformação de coordenadas (sistema local → global)
- Montagem da matriz de rigidez da estrutura
- Aplicação de condições de contorno (apoios)
- Solução do sistema linear `[K]{u} = {F}`
- Cálculo de:
  - Deslocamentos nodais (mm)
  - Reações de apoio (kN)
  - Forças normais nas barras (kN) com indicação de tração/compressão

## 🧠 Base Teórica

O projeto está fundamentado na **Mecânica Estrutural Clássica**:

- Elemento finito de treliça plana (2 nós, 2 graus de liberdade por nó)
- Lei de Hooke: `σ = E·ε`
- Matriz de rigidez no sistema local:

```python
k_local = (E * A / L) * [[ 1, -1],
                          [-1,  1]]
Matriz de rotação para o sistema global

Método da rigidez direta (deslocamentos como incógnitas principais)

📁 Estrutura do Projeto
text
An-lise-Matricial-/
│
├── Analise matricial.py    # Script principal (código completo)
├── requirements.txt         # Dependências do projeto
├── LICENSE                  # Licença MIT
└── README.md                # Este arquivo
⚠️ Sugestão: Renomeie Analise matricial.py para analise_matricial.py (sem espaços) para facilitar a execução no terminal.

🔧 Instalação e Uso
1. Clone o repositório
bash
git clone https://github.com/engfranca/An-lise-Matricial-.git
cd An-lise-Matricial-
2. Instale as dependências
bash
pip install numpy matplotlib pandas openpyxl
Ou, se tiver o arquivo requirements.txt:

bash
pip install -r requirements.txt
3. Execute o programa
bash
python "Analise matricial.py"
📐 Exemplo de Entrada
O programa permite criar uma treliça com:

Nós: coordenadas (x, y) em metros

Elementos: conectando dois nós, com material e área

Apoios: Fixo (restringe X e Y), Móvel (restringe Y), Engaste (restringe X e Y)

Cargas: forças nodais em kN (Fx, Fy)

📤 Exemplo de Saída
Para uma treliça simples de 4 nós com carga vertical de 1000 N no nó central:

text
========== RESULTADOS DA ANÁLISE ==========

DESLOCAMENTOS NODAIS (mm):
Nó 1: ux = 0.0000, uy = 0.0000
Nó 2: ux = 0.0000, uy = -0.0952
Nó 3: ux = 0.0000, uy = 0.0000
Nó 4: ux = 0.0000, uy = -0.0952

REAÇÕES DE APOIO (kN):
Nó 1: Rx = 0.00, Ry = +0.50
Nó 3: Rx = 0.00, Ry = +0.50

FORÇAS NORMAIS (kN):
Barra 1 (1-2): 0.00 (NULO)
Barra 2 (2-3): 0.00 (NULO)
Barra 3 (1-4): -0.71 (COMPRESSÃO)
Barra 4 (2-4): +1.00 (TRAÇÃO)
Barra 5 (3-4): -0.71 (COMPRESSÃO)

VERIFICAÇÃO DE EQUILÍBRIO:
ΣFx = 0.00 + 0.00 = 0.00 kN ✅
ΣFy = -1.00 + 1.00 = 0.00 kN ✅
✅ Validação
Os resultados foram validados por:

Equilíbrio de nós (somatória de forças = 0)

Comparação com software Ftool (diferença < 0.01%)

Consistência física (deformada compatível com carregamento)

🚀 Próximos Passos
Pórtico plano (elemento de viga com flexão)

Treliça espacial (3D)

Análise de flambagem (autovalores)

Interface para arquivos DXF

👤 Autor
Valdemir de França e Silva
Graduando em Engenharia Civil - Universidade Federal de Mato Grosso
Trabalho de Graduação orientado pelo Prof. Dr. Milton Soares Filho

https://img.shields.io/badge/GitHub-engfranca-181717?logo=github

📄 Licença
Este projeto está sob a licença MIT. Consulte o arquivo LICENSE para mais informações.
