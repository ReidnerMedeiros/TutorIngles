# Professor de inglês por imagem

O visitante mostra um objeto (ou uma foto na tela do celular) para a câmera do notebook. Uma rede de detecção (YOLO-World) diz o que é, um modelo de linguagem pequeno (Qwen3 0,6B, via Ollama) escreve uma frase em inglês no nível escolhido, e a voz do sistema lê a palavra e a frase. Tudo roda no notebook, sem internet.

## Como as duas tecnologias se falam

1. YOLO-World para SLM: o YOLO entrega a palavra detectada, e o SLM escreve a frase em volta dela.
2. SLM para YOLO: o visitante escreve um pedido ("só frutas"), o SLM o transforma em categorias, e o código filtra o que o YOLO pode reconhecer.

O SLM nunca decide a palavra nem a tradução para o português. Isso vem de `data/vocabulary.txt`. A frase escrita por ele só vale se passar na validação (tem a palavra, é uma frase só, só caracteres do inglês, tamanho do nível). Se falhar duas vezes, ou se o Ollama estiver fora do ar, a tela usa uma frase pronta de reserva.

## Instalação (uma vez, com internet)

1. Python 3.10 ou mais novo e o [Ollama](https://ollama.com) instalados.
2. `setup.bat` (cria o ambiente e instala as dependências).
3. `ollama pull qwen3:0.6b`
4. `.venv\Scripts\activate` e depois `python scripts\prepare_offline.py`

O passo 4 baixa os pesos do YOLO-World e o encoder de texto CLIP, fixa o vocabulário e salva `models/vocab_world.pt`. Esse arquivo é o que roda no evento.

## Rodar

`run.bat` e abrir http://127.0.0.1:8000. A tela mostra o estado de cada peça (detector, SLM e voz) embaixo da palavra.

## Celular Android (demonstração)

O celular faz o papel de câmera e tela. O notebook continua rodando o YOLO-World, o SLM e o registro de uso. Nada sai da rede local.

1. Conecte o celular e o notebook na mesma rede. A forma mais segura para o evento é o hotspot do Windows (Configurações, Rede e Internet, Hotspot móvel), que dá ao notebook o IP 192.168.137.1. Também serve o hotspot do celular com o notebook conectado nele.
2. No notebook, rode `run_mobile.bat` (ou `python scripts/run_mobile.py`). O script cria um certificado HTTPS próprio em `certs/`, mostra o endereço e um QR code.
3. No celular, aponte a câmera para o QR code ou digite o endereço (https://IP:8443).
4. O Chrome avisa que a conexão não é particular, porque o certificado é do próprio notebook. Toque em Avançado e depois em Continuar.
5. Permita o uso da câmera. A câmera traseira abre por padrão, e o botão "Trocar câmera" alterna para a frontal.

Se a câmera ao vivo não abrir, o botão "Tirar foto" abre o app de câmera do Android e envia a imagem. Ele funciona mesmo sem HTTPS.

Se o IP mostrado estiver errado (notebook com várias redes), use `python scripts/run_mobile.py --ip 192.168.137.1`.

Quando o celular conecta num Wi-Fi sem internet, o Android pode manter o tráfego no 4G/5G e a página não carrega. Se acontecer, desligue os dados móveis do celular ou, na janela que o Android mostra ("sem internet, manter conexão?"), escolha manter.

A voz usa o `speechSynthesis` do Chrome do celular. Se o Android não tiver voz em inglês instalada offline, a tela avisa. Instale o pacote em Configurações, Gerenciamento geral, Idioma, Texto para fala, e baixe o inglês antes do evento, com internet.

## Versão que roda dentro do celular (YOLO e SLM no aparelho)

Em `/mobile` há uma segunda versão em que o celular faz tudo: o YOLO-World roda em ONNX Runtime Web e o Qwen3 0,6B roda em transformers.js, os dois no Chrome do Android. O notebook só entrega os arquivos na primeira abertura. Depois disso os modelos ficam guardados no celular (Cache API) e nenhuma imagem sai do aparelho. A lógica de iscas, validação da frase e frases de reserva é a mesma do Python, portada para `static/mobile/logic.js`.

Preparação (uma vez, no notebook, com internet):

1. `python scripts/prepare_offline.py` (se ainda não rodou).
2. `python scripts/export_mobile.py`. Exporta o YOLO-World para ONNX, baixa o Qwen3 0,6B em ONNX (cerca de 1 GB nas duas quantizações) e gera o arquivo `ingles_celular.zip`.

Sem notebook nenhum, só com o celular: abra `colab/preparar_modelos.ipynb` no Google Colab (envie o caderno para o Google Drive e abra com o Colab), execute tudo e envie o `ingles_por_imagem.zip` quando pedir. Ele gera o `ingles_celular.zip` no seu Drive.

Para usar só no celular, sem notebook: copie `ingles_celular.zip` para o Download do celular e siga o `LEIAME.txt` de dentro dele. Em resumo, instala o Termux (F-Droid), roda `pkg install python unzip`, descompacta, entra na pasta e roda `python serve.py`. Depois abre http://localhost:8080 no Chrome e toca em Iniciar. O endereço localhost vale como seguro para o Chrome, então a câmera funciona sem HTTPS e sem certificado.

Para usar pelo notebook (celular só como tela e processamento): `run_mobile.bat --local-ai` e abra o QR code. Na primeira vez o celular baixa os modelos pelo Wi-Fi do notebook e guarda no cache.

A tela mostra o tempo do YOLO em cada quadro e o tempo que o SLM levou para escrever a frase, o que serve para a demonstração. Enquanto o SLM carrega, a página já detecta e usa as frases de reserva. Se o Chrome do celular tiver WebGPU, os dois modelos usam a GPU; senão rodam na CPU (WebAssembly), que é bem mais lento, principalmente o SLM.

Limites desta versão: o Termux precisa ficar aberto enquanto o app é usado (é ele que entrega os arquivos para o Chrome). O pedido do visitante é entendido só por palavras-chave (sem chamar o SLM). Não há registro de uso em CSV.

Rodar o notebook sozinho continua igual: `run.bat` e http://127.0.0.1:8000.

## Ensaio antes do evento

1. Desligue o Wi-Fi e rode `run.bat`. Se algo tentar baixar arquivo, vai quebrar aqui e não no estande.
2. `python scripts\eval_slm.py` gera frases para 30 palavras nos dois níveis, mostra a taxa de aprovação e salva `logs/avaliacao_slm.csv`. Leia as frases e marque a coluna `correta_manual`: a validação automática não pega erro de gramática.
3. `python scripts\bench_detector.py fotos\` mede acerto e velocidade do detector com fotos suas. Nomeie cada foto com a palavra esperada no começo (`apple_1.jpg`). Tire algumas filmando a tela do celular com a câmera do notebook, que é o cenário real.
4. Confira a voz: no console do navegador, `speechSynthesis.getVoices()`. A tela só usa vozes locais (`localService`), porque as vozes online do Chrome e do Edge falham sem rede.

Durante o uso, `logs/uso.csv` registra cada aula (palavra, nível, se a frase veio do SLM ou da reserva, tempo). `http://127.0.0.1:8000/api/stats` mostra o resumo. Esses números alimentam a seção de Resultados do banner.

## Ajustes

Variáveis de ambiente: `DET_CONF` (confiança mínima, padrão 0,30), `DET_IMGSZ` (640), `OLLAMA_MODEL` (qwen3:0.6b), `YW_BASE` (yolov8s-worldv2.pt; troque por `yolov8m-worldv2.pt` se o notebook aguentar), `SLM_TIMEOUT`, `SLM_ATTEMPTS`.

Para mudar o vocabulário, edite `data/vocabulary.txt` e rode `prepare_offline.py` de novo. A categoria `ignore` guarda classes isca (pessoa, mão, celular): se o detector achar isso com mais confiança sobre a mesma área de um objeto, o objeto é descartado. É o que evita ensinar "controle remoto" quando a câmera enxerga só o celular do visitante.

## Estrutura

```
app/        servidor, detector, SLM, aula e validação, registro de uso
static/     tela (HTML, CSS, JS sem CDN)
data/       vocabulary.txt
scripts/    prepare_offline.py, eval_slm.py, bench_detector.py
tests/      pytest (python -m pytest)
```

## O que ainda não foi testado

Os testes do Python rodam com `python -m pytest`, e os da versão do celular com `node tests/mobile_logic.test.mjs`. Os testes automáticos cobrem vocabulário, validação, frases de reserva, filtro de iscas, foco por categoria e a API, com detector e SLM simulados. Não foram rodados com o YOLO-World real nem com o Ollama real, porque o ambiente onde o código foi escrito não tinha acesso aos pesos nem ao Ollama. Precisão e velocidade do YOLO-World no seu notebook e a qualidade das frases do Qwen 0,6B só saem do ensaio acima. A tela (câmera, caixas e voz) também nunca foi aberta num navegador. No modo celular, foram testados só o certificado, o servidor HTTPS e o QR code; a câmera ao vivo no Chrome do Android com certificado próprio e a voz do celular precisam ser conferidas no seu Poco X7 Pro. Na versão `/mobile`, a página foi testada num Chrome de verdade com câmera falsa e um modelo ONNX sintético no lugar do YOLO (câmera, ONNX Runtime, detecção, aula e cache funcionaram). Não foram testados o YOLO-World real exportado, o Qwen3 0,6B no transformers.js, o WebGPU nem a velocidade no Poco.
