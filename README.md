# Torneio de Jogos

Mata-mata de votação para escolher um jogo em grupo.

## Rodar no Windows

1. Instale o Flask com `py -m pip install Flask`.
2. Rode `py app.py` na pasta do projeto.
3. Abra [a tela de entrada](http://localhost:5000/) e acesse o painel do anfitrião para iniciar o torneio.

O servidor imprime uma senha temporária no terminal. Para definir uma senha fixa, crie o arquivo local `.senha-anfitriao` com a senha em uma linha ou defina a variável `TORNEIO_CODIGO_ANFITRIAO`.

Para compartilhar a votação pela internet, configure o ngrok e execute `Start.bat`. O script encontra o ngrok na pasta do projeto ou no PATH. Envie aos jogadores o endereço público exibido pelo ngrok.
