"""Provider factories: one place that maps configuration to pipecat services."""

from pipecat.services.cartesia.tts import CartesiaTTSService
from pipecat.services.cartesia.turns.stt import CartesiaTurnsSTTService
from pipecat.services.deepgram.flux.stt import DeepgramFluxSTTService
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.deepgram.tts import DeepgramTTSService
from pipecat.services.groq.llm import GroqLLMService
from pipecat.services.groq.tts import GroqTTSService
from pipecat.services.llm_service import LLMService
from pipecat.services.stt_service import STTService
from pipecat.services.tts_service import TTSService

from voice_agent import config
from voice_agent.booking_db import BookingDB
from voice_agent.tools import PolicyFirewall, register_booking_tools

STT_MODES = ("nova", "flux", "flux_eager", "cartesia", "cartesia_eager", "whisper")
LLM_PROVIDERS = ("groq", "ollama")
TTS_PROVIDERS = ("cartesia", "deepgram", "groq", "kokoro")


def build_stt(mode: str) -> STTService:
    key = config.DEEPGRAM_API_KEY
    if mode == "nova":
        settings = DeepgramSTTService.Settings()
        if config.DEEPGRAM_ENDPOINTING_MS is not None:
            settings.endpointing = config.DEEPGRAM_ENDPOINTING_MS
        return DeepgramSTTService(api_key=key, settings=settings)
    if mode in ("flux", "flux_eager"):
        return DeepgramFluxSTTService(api_key=key, enable_eager_end_of_turn=mode == "flux_eager")
    if mode in ("cartesia", "cartesia_eager"):
        return CartesiaTurnsSTTService(
            api_key=config.CARTESIA_API_KEY, enable_eager_end_of_turn=mode == "cartesia_eager"
        )
    if mode == "whisper":
        from pipecat.services.whisper.stt import WhisperSTTService  # needs the "local" extra

        return WhisperSTTService(
            device="cpu",
            compute_type="int8",
            settings=WhisperSTTService.Settings(model=config.WHISPER_MODEL),
        )
    raise ValueError(f"STT_MODE must be one of {STT_MODES}, got {mode!r}")


def build_llm(firewall: PolicyFirewall | None = None) -> LLMService:
    if config.LLM_PROVIDER == "ollama":
        from pipecat.services.ollama.llm import OLLamaLLMService

        llm: LLMService = OLLamaLLMService(
            base_url=config.OLLAMA_URL,
            settings=OLLamaLLMService.Settings(
                model=config.OLLAMA_MODEL,
                max_tokens=95,
                temperature=0.25,
                extra={
                    "extra_body": {
                        "keep_alive": "30m",
                        "options": {"num_ctx": 1536, "num_predict": 95},
                    }
                },
            ),
        )
    elif config.LLM_PROVIDER == "groq":
        llm = GroqLLMService(
            api_key=config.GROQ_API_KEY,
            settings=GroqLLMService.Settings(
                model=config.GROQ_MODEL, reasoning_effort=config.GROQ_REASONING_EFFORT
            ),
        )
    else:
        raise ValueError(f"LLM_PROVIDER must be one of {LLM_PROVIDERS}, got {config.LLM_PROVIDER!r}")

    if firewall is None:
        firewall = PolicyFirewall(BookingDB(config.BOOKING_DB_PATH))
    register_booking_tools(llm, firewall)
    return llm


def build_tts(provider: str) -> TTSService:
    if provider == "cartesia":
        return CartesiaTTSService(
            api_key=config.CARTESIA_API_KEY,
            settings=CartesiaTTSService.Settings(voice=config.CARTESIA_VOICE_ID),
        )
    if provider == "deepgram":
        return DeepgramTTSService(
            api_key=config.DEEPGRAM_API_KEY,
            settings=DeepgramTTSService.Settings(voice=config.DEEPGRAM_TTS_VOICE),
        )
    if provider == "groq":
        return GroqTTSService(
            api_key=config.GROQ_API_KEY,
            settings=GroqTTSService.Settings(voice=config.GROQ_TTS_VOICE),
        )
    if provider == "kokoro":
        from pipecat.services.kokoro.tts import KokoroTTSService  # needs the "local" extra

        return KokoroTTSService(settings=KokoroTTSService.Settings(voice=config.KOKORO_VOICE))
    raise ValueError(f"TTS_PROVIDER must be one of {TTS_PROVIDERS}, got {provider!r}")
