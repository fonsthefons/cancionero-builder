# Future work

## cancionero-coro: better playback sound

Now: playback uses `organNote` (web/js/melody.js), plain synthesized tones. No size cost, and muting a voice is easy because each voice is played separately. It sounds like an organ, not a choir or piano.

Option later: a soundfont.
- abcjs soundfonts are base64 MP3 JS files, one per instrument. Sizes are from memory, not measured: piano roughly 1-2 MB, simpler instruments smaller.
- Offline single-HTML books would grow by a few MB per instrument.
- Smaller: trim to the choir's range with one sample every 3-4 notes and let the browser pitch-shift the rest (piano maybe under 300 KB, lower quality).
- Check first: measure the real sizes (download the files into `scratch/`), and see whether the vendored `abcjs-basic-min.js` includes `ABCJS.synth`.
- Risk: `ABCJS.synth` per-voice mute on a multi-staff score is untested. Fallback: build a filtered ABC for playback only.
