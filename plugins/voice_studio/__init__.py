"""Voice Agent Builder backend (Saju Rai Studio).

A bundled dashboard plugin: definitions, a provider-pluggable STT -> LLM -> TTS turn
pipeline and a telephony adapter seam. The REST door lives in ``dashboard/plugin_api.py``
(mounted at ``/api/plugins/voice_studio/``); the desktop UI is ``apps/desktop/src/app/studio/voice``.
"""
