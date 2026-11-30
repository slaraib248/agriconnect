# Feature 2 (Part 2 of 2): Audio-First Voice UI, Voice Test Lab & Language Matrix

Saved requirements for Phase 5:

## AUDIO-FIRST UI (`/app/ai-voice`, keep the current layout and chips)
- Answers auto-play. Big Play, Replay and Slow buttons with icons.
- Tap-to-talk mic with a clear cue and waveform.
- Language picker as native-script tiles with "Hear sample".
- "Read this page aloud" on dashboard cards (bids, prices, rewards, shipments).
- Voice navigation in every language ("open live bids", "track my shipment", "go back", "help") through an editable intent table. Say aloud what was understood before navigating.
- Spoken errors and on-screen captions.
- Money actions (listing, bid, payment): repeat details aloud and require spoken or tapped confirmation.
- Quick chips in the selected language.

## TESTS in Test Lab
- 5 golden queries per language (price, best market, bids, rewards, shipment status). Check script, numbers match the DB, valid audio.
- Negative tests: silence, unsupported language, provider timeout, missing data, prompt injection.
- A failing language is auto-marked `text_only`.
- Add a Language Support Matrix page.

## DEMO
- Farmer asks the Kannada tomato question by voice and hears a Kannada answer.
