#!/usr/bin/env python3
import os, sys, wave, tempfile, subprocess, time
import numpy as np, pyaudio, requests
from faster_whisper import WhisperModel
import ctypes

ERROR_HANDLER_FUNC = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_int,
                                       ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p)
def py_error_handler(filename, line, function, err, fmt): pass
c_error_handler = ERROR_HANDLER_FUNC(py_error_handler)
try:
    asound = ctypes.cdll.LoadLibrary('libasound.so.2')
    asound.snd_lib_error_set_handler(c_error_handler)
except:
    pass

WAKE_WORDS      = ["bode", "butch", "botch", "bodi", "body", "bud", "vode", "boat"]
BYE_WORDS       = ["tchau bode", "pode descansar", "até logo bode", "encerrar", "desligar", "morre bode"]
OLLAMA_URL      = "http://localhost:11434/api/generate"
OLLAMA_MODEL    = "dolphin3"
PIPER_BIN       = os.path.expanduser("~/bode/piper/piper")
PIPER_MODEL     = os.path.expanduser("~/bode/voices/piper/pt_BR-faber-medium.onnx")
WHISPER_MODEL   = "small"
WHISPER_LANG    = "pt"
SAMPLE_RATE     = 32000
CHUNK           = 1024
SILENCE_RMS     = 4000
WAKE_RMS        = 3500
SILENCE_SECONDS = 1.5
piper_falando = False


SYSTEM_PROMPT = """Você é o Bode, assistente de voz local.
Responda SEMPRE em português brasileiro correto.
Máximo 2 frases curtas e diretas.
Sem listas, sem números, sem markdown.
Seja natural como uma conversa falada."""

print("[Bode] Carregando Whisper...", flush=True)
whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
print("[Bode] Whisper pronto.", flush=True)
audio = pyaudio.PyAudio()

def encontrar_dispositivo(nome):
    # Prefere o dispositivo PipeWire/alsa_input (não hw: direto)
    melhor = None
    for i in range(audio.get_device_count()):
        info = audio.get_device_info_by_index(i)
        if info['maxInputChannels'] > 0 and nome.lower() in info['name'].lower():
            # Prefere alsa_input sobre hw: direto
            if 'hw:' not in info['name']:
                print(f"[Bode] Microfone encontrado: [{i}] {info['name']}", flush=True)
                return i
            melhor = i  # guarda hw: como fallback
    if melhor:
        print(f"[Bode] Microfone fallback: [{melhor}]", flush=True)
        return melhor
    return 10  # pipewire genérico
INPUT_DEVICE = encontrar_dispositivo("C920")

def rms(data):
    arr = np.frombuffer(data, dtype=np.int16)
    return np.sqrt(np.mean(arr.astype(np.float32)**2))

def gravar_ate_silencio():
    stream = audio.open(format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE,
                        input=True, input_device_index=INPUT_DEVICE,
                        frames_per_buffer=CHUNK)
    print("[Bode] Gravando...", flush=True)
    frames = []
    chunks_silencio = 0
    max_silencio = int(SILENCE_SECONDS * SAMPLE_RATE / CHUNK)

    while True:
        data = stream.read(CHUNK, exception_on_overflow=False)
        frames.append(data)
        if rms(data) < SILENCE_RMS:
            chunks_silencio += 1
            if chunks_silencio >= max_silencio:
                break
        else:
            chunks_silencio = 0

    stream.stop_stream()
    stream.close()

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    with wave.open(tmp.name, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(audio.get_sample_size(pyaudio.paInt16))
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(b''.join(frames))
    return tmp.name

def transcrever(wav_path):
    segs, _ = whisper.transcribe(wav_path, language=WHISPER_LANG, beam_size=1)
    texto = " ".join(s.text for s in segs).strip()
    os.unlink(wav_path)
    return texto

def perguntar_ollama(pergunta):
    try:
        r = requests.post(OLLAMA_URL, json={
            "model": OLLAMA_MODEL,
            "prompt": pergunta,
            "system": SYSTEM_PROMPT,
            "stream": False,
            "options": {"temperature": 0.7, "num_predict": 120}
        }, timeout=60)
        return r.json().get("response", "").strip()
    except Exception as e:
        return f"Erro: {e}"

def falar(texto):
    global piper_falando
    piper_falando = True
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    subprocess.run([PIPER_BIN, "--model", PIPER_MODEL, "--output_file", tmp.name],
                   input=texto.encode(), capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-i", tmp.name, "-filter:a", "volume=3.0",
                    "/tmp/bode_loud.wav"], capture_output=True)
    subprocess.run(["aplay", "-D", "default", "/tmp/bode_loud.wav"], capture_output=True)
    os.unlink(tmp.name)
    time.sleep(1.0)
    piper_falando = False

def ouvir_wake_word():
    janela = int(3 * SAMPLE_RATE / CHUNK)
    stream = audio.open(format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE,
                        input=True, input_device_index=INPUT_DEVICE,
                        frames_per_buffer=CHUNK)
    # Limpa buffer acumulado
    time.sleep(0.5)
    for _ in range(int(2 * SAMPLE_RATE / CHUNK)):
        stream.read(CHUNK, exception_on_overflow=False)

    print("[Bode] Aguardando 'BODE'...", flush=True)
    frames = []

    while True:
        data = stream.read(CHUNK, exception_on_overflow=False)
        frames.append(data)
        if len(frames) > janela:
            frames.pop(0)

        if len(frames) == janela and rms(data) > WAKE_RMS and not piper_falando:
            tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
            with wave.open(tmp.name, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(audio.get_sample_size(pyaudio.paInt16))
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(b''.join(frames))

            segs, _ = whisper.transcribe(tmp.name, language=WHISPER_LANG, beam_size=1)
            os.unlink(tmp.name)
            texto = " ".join(s.text for s in segs).lower()
            print(f"[wake] '{texto}'", flush=True)

            if any(w in texto for w in WAKE_WORDS):
                stream.stop_stream()
                stream.close()
                return

print("=" * 45, flush=True)
print("  BODE — Assistente de Voz Local", flush=True)
print("  Fala 'Bode' para ativar", flush=True)
print("=" * 45, flush=True)
falar("perigo delegado Bode na área, pode falar.")

while True:
    try:
        ouvir_wake_word()
        falar("Pode falar, dog.")

        while True:
            wav = gravar_ate_silencio()
            pergunta = transcrever(wav)

            if not pergunta:
                falar("Não entendi.")
                continue

            print(f"[Tu] {pergunta}", flush=True)

            if any(w in pergunta.lower() for w in BYE_WORDS):
                falar("Falou dog!")
                print("[Bode] Modo conversa encerrado.", flush=True)
                time.sleep(3)
                _flush = audio.open(format=pyaudio.paInt16, channels=1,
                                    rate=SAMPLE_RATE, input=True,
                                    input_device_index=INPUT_DEVICE,
                                    frames_per_buffer=CHUNK)
                for _ in range(int(3 * SAMPLE_RATE / CHUNK)):
                    _flush.read(CHUNK, exception_on_overflow=False)
                _flush.stop_stream()
                _flush.close()
                break

            resposta = perguntar_ollama(pergunta)
            print(f"[Bode] {resposta}", flush=True)
            falar(resposta)

    except KeyboardInterrupt:
        print("\n[Bode] Encerrando...", flush=True)
        falar("Falouras dog.")
        audio.terminate()
        sys.exit(0)
