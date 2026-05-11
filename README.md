# Bode 🐐 — Assistente de Voz Local

Assistente de voz offline rodando em homelab, sem nuvem e sem API externa.

## Stack

- **LLM:** Ollama + Dolphin3 (uncensored)
- **STT:** faster-whisper (Whisper small, PT-BR)
- **TTS:** Piper TTS (voz pt_BR-faber-medium)
- **Áudio:** PipeWire + PyAudio
- **Hardware testado:** Intel i5-7200U, 7GB RAM, sem GPU

## Funcionamento

Fala "Bode" → modo conversa → faz perguntas à vontade → fala "desligar" → volta a aguardar

## Instalação

### Dependências do sistema
```bash
sudo apt install -y python3.12 python3.12-venv portaudio19-dev ffmpeg pipewire pipewire-pulse wireplumber
```

### Ollama + modelo
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull dolphin3
```

### Piper TTS
```bash
mkdir -p voices/piper
wget https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_x86_64.tar.gz
tar -xzf piper_linux_x86_64.tar.gz && rm piper_linux_x86_64.tar.gz
wget -P voices/piper https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx
wget -P voices/piper https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx.json
```

### Python
```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Uso
```bash
source venv/bin/activate
python bode.py
```

## Configuração

Edita as constantes no topo do `bode.py`:

| Variável | Descrição |
|---|---|
| `WAKE_WORDS` | Palavras que ativam o assistente |
| `BYE_WORDS` | Palavras que encerram o modo conversa |
| `OLLAMA_MODEL` | Modelo Ollama a usar |
| `WAKE_RMS` | Threshold de detecção de voz (calibrar conforme hardware) |
| `SILENCE_RMS` | Threshold de silêncio para encerrar gravação |

## Limitações

Hardware sem GPU é o principal gargalo — delay de 5-10s por interação num i5-7200U. Para uso real, recomenda-se mínimo 16GB RAM e GPU NVIDIA com 8GB+ VRAM.

## Serviço systemd

Para rodar em background e arrancar no boot, ver `bode.service` como referência.
