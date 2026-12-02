---
sidebar_position: 11
title: "Voice Agent Builder"
description: "Define a voice agent in Saju Rai Desktop, test it with your microphone, see per-stage latency, and export it as JSON"
---

# Voice Agent Builder

The Voice Agent Builder is a Desktop page (`/voice-studio`) for designing a voice agent and talking to it
in the app. It reuses the speech stack described in [Voice Mode](./voice-mode): the same STT and TTS
providers, the same keys, the same offline engines. Nothing new to install for the basics.

The backend is the bundled `voice_studio` plugin (`plugins/voice_studio/`); the page is
`apps/desktop/src/app/studio/voice/`.

## What you define

| Field | Notes |
|---|---|
| Persona, system prompt | Combined into the model's system message |
| Language, voice id, speed | Voice ids are provider-specific (Edge, OpenAI, ElevenLabs, ...) |
| Providers | Per stage: speech to text, language model, text to speech. Blank follows your config |
| Knowledge snippets | Title + text, injected as "use only when relevant" context |
| Allowed tools | Recorded in the definition for deployment. The in-app test does not execute tools |
| Call flow | Ordered steps. The current step's instruction is added to the prompt; a step advances manually or after N turns |
| Recording notice, AI disclosure | Always present, see below |

Definitions are stored one JSON file per agent in `<HERMES_HOME>/voice_studio/agents/` (profile aware).
**Export JSON** downloads the same file; **Import JSON** validates it server side and saves it under a
new id if the id is taken. A definition never contains credentials.

## Testing live

1. Tick the consent box. Until then the microphone and text input are disabled and the server refuses turns.
2. Hold to talk (or type). Each turn runs STT, then the model, then TTS, and plays the reply.
3. The transcript lists every turn with the provider used per stage and its latency (`STT`, `LLM`, `TTS`, total),
   plus the running average. **Export transcript** saves text and timings only; audio is never stored.

Tests run against the draft on screen, saved or not. Conversation history lives in the page only.

If a cloud STT or TTS stage fails, the turn retries once on the offline `hermes-local` adapter
(local Whisper for STT, Piper for TTS) when it is installed, and the transcript shows the fallback. A TTS failure
still returns the reply text.

## Recording consent and AI disclosure

Every definition carries a **recording notice** and an **AI disclosure line** by default. You can reword them
but not remove them: a blank value resets to the default. Both are shown before a session starts, the
disclosure is included in the model's instructions, and the model is told to answer honestly if asked whether it is
a human. You are responsible for any additional consent your jurisdiction requires before recording real callers.

## Providers and credentials

Provider adapters delegate to the existing stack; the plugin never reads or stores a secret.

| Stage | Adapter | Backed by |
|---|---|---|
| STT | `hermes` | `stt.provider` in `config.yaml` (local faster-whisper, Groq, OpenAI, Mistral, ElevenLabs, ...) |
| STT | `hermes-local` | The already-installed local backend only (offline) |
| LLM | `hermes` | Auxiliary client task `voice_studio`; pin a model with `auxiliary.voice_studio.provider` / `.model` |
| TTS | `hermes` | `tts.provider` in `config.yaml` (Edge by default, OpenAI, ElevenLabs, ...) |
| TTS | `hermes-local` | Piper (offline) |
| any | `mock` | Fixed output, for tests and demos without credentials |

API keys go in `.env` (or the credential pool) exactly as for Voice Mode. Set the page-wide defaults in `config.yaml`:

```yaml
voice_studio:
  providers:
    stt: hermes
    llm: hermes
    tts: hermes
```

Additional providers can be registered with `plugins.voice_studio.providers.register_provider(stage, name, factory)`
implementing `SpeechToText`, `ChatModel` or `SpeechSynth`.

## Telephony (interface only)

`plugins/voice_studio/telephony.py` defines `TelephonyAdapter` (`start_call`, `end_call`, `get_call`,
`deliver_utterance`) and a `MockTelephonyAdapter`. No carrier is integrated. The contract requires the caller
to attest that the recording notice and AI disclosure were announced before a call can start. REST:
`POST /api/plugins/voice_studio/telephony/calls`, `.../calls/{id}/utterance`, `DELETE .../calls/{id}`.

## REST reference

All routes are under `/api/plugins/voice_studio/`: `GET /meta`, `GET /agents`, `GET|PUT|DELETE /agents/{id}`,
`GET /agents/{id}/export`, `POST /agents/import`, `POST /turn` (body: `definition` or `agent_id`, `consent`,
`text` or `audio_b64` + `audio_mime`, `history`, `step_index`, `turns_in_step`).
