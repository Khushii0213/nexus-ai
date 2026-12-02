import { useEffect, useRef, useState } from "react";
import { Mic, Square, Volume2 } from "lucide-react";
import type { Preferences } from "./types";
export function useVoice(prefs: Preferences, notify: (s: string) => void) {
  const rec = useRef<any>(null);
  const [listening, setListening] = useState(false),
    [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const synth = window.speechSynthesis,
    Recognition =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;
  useEffect(() => {
    if (!synth) return;
    const sync = () => setVoices(synth.getVoices());
    sync();
    synth.addEventListener("voiceschanged", sync);
    return () => {
      synth.removeEventListener("voiceschanged", sync);
      synth.cancel();
      rec.current?.abort();
    };
  }, [synth]);
  function record(onText: (text: string) => void) {
    if (rec.current) {
      rec.current.stop();
      return;
    }
    if (!Recognition || !prefs.allow_speech_service) {
      notify("Enable browser speech recognition under Voice Studio first.");
      return;
    }
    const r = new Recognition();
    rec.current = r;
    r.interimResults = false;
    r.continuous = false;
    r.onresult = (e: any) =>
      onText(
        Array.from(e.results as any[], (v: any) => v[0].transcript).join(" "),
      );
    r.onend = () => {
      setListening(false);
      rec.current = null;
    };
    r.onerror = (e: any) => notify("Microphone: " + e.error);
    try {
      r.start();
      setListening(true);
    } catch {
      rec.current = null;
      notify("Microphone could not start.");
    }
  }
  function speak(text: string) {
    if (!synth) return;
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice =
      voices.find((v) => v.name === prefs.voice) ||
      voices.find((v) => v.localService) ||
      null;
    synth.speak(utterance);
  }
  return {
    record,
    speak,
    stop: () => {
      synth?.cancel();
      rec.current?.stop();
    },
    voices,
    available: !!Recognition,
    playback: !!synth,
    listening,
  };
}
export type Voice = ReturnType<typeof useVoice>;
export function VoicePanel({
  v,
  prefs,
  save,
  send,
}: {
  v: Voice;
  prefs: Preferences;
  save: (p: Preferences) => void;
  send: (s: string) => void;
}) {
  const [transcript, set] = useState("");
  return (
    <>
      <div className="panel">
        <h3>Microphone and transcription</h3>
        <p>
          Your browser may send audio to its speech service. Recording begins
          when you press the microphone.
        </p>
        <label className="check">
          <input
            type="checkbox"
            disabled={!v.available}
            checked={prefs.allow_speech_service}
            onChange={(e) =>
              save({ ...prefs, allow_speech_service: e.target.checked })
            }
          />
          Allow browser speech recognition
        </label>
        {!v.available && (
          <small>Speech recognition is unavailable in this browser.</small>
        )}
        <div className="actions">
          <button
            className="primary"
            disabled={!v.available || !prefs.allow_speech_service}
            onClick={() => v.record(set)}
          >
            <Mic size={15} />
            {v.listening ? "Stop recording" : "Record"}
          </button>
        </div>
        <label>
          Transcript
          <textarea
            value={transcript}
            onChange={(e) => set(e.target.value)}
            placeholder="Your transcribed words appear here"
          />
        </label>
        <button disabled={!transcript.trim()} onClick={() => send(transcript)}>
          Send as voice conversation
        </button>
      </div>
      <div className="panel">
        <h3>Speech playback</h3>
        <label>
          Voice
          <select
            value={prefs.voice}
            onChange={(e) => save({ ...prefs, voice: e.target.value })}
          >
            <option value="">Browser default</option>
            {v.voices
              .filter((v) => v.localService)
              .map((v) => (
                <option key={v.voiceURI}>{v.name}</option>
              ))}
          </select>
        </label>
        <div className="actions">
          <button
            disabled={!v.playback}
            onClick={() => v.speak(transcript || "Welcome to Nexus.")}
          >
            <Volume2 size={15} />
            Preview
          </button>
          <button disabled={!v.playback} onClick={v.stop}>
            <Square size={14} />
            Stop
          </button>
        </div>
      </div>
    </>
  );
}
