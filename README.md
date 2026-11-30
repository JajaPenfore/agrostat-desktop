# AgroStat Desktop

Programa de **estatística experimental agrícola** para Windows. Funciona sem internet e não exige conhecimento de programação.

![Visão geral do AgroStat](docs/tela-visao-geral.png)

## O que ele faz

- **Análise de variância (ANOVA)** nos delineamentos mais usados no campo:
  - DIC – Delineamento Inteiramente Casualizado
  - DBC – Delineamento em Blocos Casualizados
  - Fatorial A × B (em DIC ou em blocos)
  - DQL – Quadrado Latino
  - Parcelas subdivididas (*split-plot*)
- **Comparação de médias** pelo teste de Tukey (com letras) e pelo teste t com ajuste de Holm.
- **Conferência dos pressupostos**: normalidade dos resíduos (Shapiro-Wilk), homogeneidade de variâncias (Brown-Forsythe), gráfico Q-Q e gráfico de resíduos.
- **Comparação entre variáveis**: correlação de Pearson e de Spearman e regressão linear.
- **Planejamento do ensaio**: sorteio dos tratamentos nas parcelas (croqui).
- **Importação** de planilhas CSV, TSV e Excel (.xlsx). **Exportação** de relatórios (HTML e RTF/Word) e de tabelas (CSV).
- Exemplos prontos de café, soja, feijão, alface, braquiária e eucalipto.

## Como baixar e usar (Windows)

1. Abra a página **[Releases](../../releases/latest)** deste repositório.
2. Em **Assets**, baixe o arquivo **`AgroStat.exe`**.
3. Dê dois cliques no arquivo. Não é preciso instalar nada.

Outra forma de baixar: na aba **Actions**, abra a execução mais recente marcada com ✓ e baixe **AgroStat-Windows** em **Artifacts**. Vem um `.zip` com o `AgroStat.exe` dentro.

**Avisos normais na primeira vez:**

- O programa pode levar **de 10 a 30 segundos** para abrir. O `.exe` traz o Python e as bibliotecas de cálculo dentro dele e precisa descompactá-los a cada abertura.
- O Windows pode mostrar **"O Windows protegeu o computador"**. Clique em **Mais informações** e depois em **Executar assim mesmo**. O aviso aparece porque o arquivo não tem uma assinatura digital (um certificado pago), não porque haja algo errado com ele.

Seus projetos e o registro de erros (`agrostat.log`) ficam na pasta `%APPDATA%\AgroStat`. Para abri-la, cole esse endereço na barra do Explorador de Arquivos.

## Telas

| Tabela da ANOVA e teste de Tukey | Comparações e gráficos de resíduos |
|---|---|
| ![ANOVA](docs/tela-anova.png) | ![Tukey e gráficos](docs/tela-tukey-graficos.png) |

## Como rodar a partir do código (opcional, qualquer sistema)

Para quem prefere usar o Python diretamente (Windows, macOS ou Linux), com Python 3.10 ou mais recente:

```bash
pip install -r requirements.txt
python agrostat.py
```

No Linux, o Tkinter costuma vir separado: `sudo apt install python3-tk`.

Para conferir se tudo está funcionando, rode o auto-teste embutido. Ele abre todas as telas, faz uma ANOVA de exemplo e grava `self_test_ok.txt` na pasta de dados:

```bash
python agrostat.py --self-test
```

## O que mudou na versão 2.0.1

Esta versão **não muda o funcionamento nem a ideia do aplicativo**. As mudanças foram:

**Correções**

1. **Erros invisíveis no `.exe`.** Se algum botão encontrasse um erro inesperado, o Tkinter só escrevia a mensagem no console. Como o `.exe` não tem console, o botão simplesmente "não fazia nada", sem aviso. Agora o erro aparece numa janela e fica gravado em `agrostat.log`.
2. **Pasta de cache dos gráficos.** O programa tentava guardar o cache do matplotlib (a biblioteca de gráficos) na pasta do AgroStat, mas definia isso tarde demais, depois de carregar a biblioteca, e a configuração era ignorada. Agora é definida antes.
3. **Empacotamento do `.exe`.** O componente `PIL._tkinter_finder`, que desenha a barra de ferramentas dos gráficos, não era incluído automaticamente. Sem ele, o `.exe` fechava ao abrir. Agora é incluído explicitamente na receita de geração.
4. **Limpeza:** uma variável calculada e nunca usada foi removida, e um conjunto com valores repetidos (`{0, 1, 0.0, 1.0}`) foi simplificado para `{0, 1}`. Nenhuma das duas mudanças altera o resultado.

**Tradução**

- Os 74 comentários e descrições internas do código que estavam em inglês foram traduzidos para o português. A interface já estava toda em português. Foi verificado automaticamente que a tradução não alterou nenhuma linha de lógica: a estrutura do programa (AST) é idêntica antes e depois.

## Como os resultados foram verificados

- **Estatística:** em 11 conjuntos de dados (os 5 delineamentos, os 5 exemplos de culturas e o café), as somas de quadrados, as estatísticas F e os valores-p são **idênticos** aos do [statsmodels](https://www.statsmodels.org/), biblioteca estatística de referência em Python. Isso inclui o erro (a) das parcelas subdivididas. O teste fica em [`testes/verificar_estatistica.py`](testes/verificar_estatistica.py) e roda automaticamente a cada atualização.
- **Interface:** um teste automático abriu cada exemplo e acionou todos os botões, listas, opções e menus (540 cliques), sem nenhum erro.
- **Entrada e saída:** CSV com vírgula decimal, ponto de milhar, aspas, BOM, codificação Latin-1, arquivos vazios ou corrompidos, Excel com várias abas, e projetos JSON inválidos. Todos os erros esperados mostram mensagens claras em português.
- **Executável:** o `.exe` só é publicado depois de passar no auto-teste dentro do próprio servidor Windows do GitHub.

## Como gerar o `.exe` de novo

A geração é automática pelo **GitHub Actions** (arquivo [`.github/workflows/gerar-exe.yml`](.github/workflows/gerar-exe.yml)):

- **A cada atualização na branch `main`:** o `.exe` é gerado, testado e guardado na aba **Actions**, em **Artifacts**.
- **Para publicar na página Releases:** vá em **Actions**, clique em **Gerar AgroStat.exe**, depois em **Run workflow**, deixe marcada a opção **"Publicar o AgroStat.exe na página Releases?"** e clique no botão verde **Run workflow**. Em cerca de 5 minutos a versão (por exemplo `v2.0.1`, lida de `__version__` no `agrostat.py`) aparece em **Releases** com o `.exe` anexado. Se a versão já existir, só o `.exe` é substituído.
- **Versão criada à mão** pelo botão **Draft a new release**: o `.exe` também é gerado, testado e anexado a ela.

Para gerar à mão num computador Windows com Python:

```bash
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --onefile --windowed --name AgroStat --hidden-import PIL._tkinter_finder agrostat.py
```

O arquivo final fica em `dist\AgroStat.exe`.
