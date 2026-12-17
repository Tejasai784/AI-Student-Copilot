import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import { VoiceCapabilities } from '../types';
import {
  getSpeechRecognitionCtor,
  isMediaRecorderSupported,
  isSpeechRecognitionSupported,
  isSpeechSynthesisSupported,
  StreamingSpeechQueue,
} from '../lib/voice';

export type SttEngineMode = 'browser' | 'cloud';

export interface UseVoiceAssistantOptions {
  contextHint?: string;
  onTranscriptUpdate?: (text: string, isFinal: boolean) => void;
  onAutoSendFinal?: (finalText: string) => void;
}

const STT_PREF_STORAGE_KEY = 'asip_stt_mode';

function readStoredSttMode(): SttEngineMode | null {
  try {
    const val = window.localStorage.getItem(STT_PREF_STORAGE_KEY);
    return val === 'cloud' || val === 'browser' ? val : null;
  } catch {
    return null;
  }
}

function saveStoredSttMode(mode: SttEngineMode): void {
  try {
    window.localStorage.setItem(STT_PREF_STORAGE_KEY, mode);
  } catch {
    // ignore storage errors
  }
}

export function useVoiceAssistant(options: UseVoiceAssistantOptions = {}) {
  const { contextHint, onTranscriptUpdate, onAutoSendFinal } = options;

  const [capabilities, setCapabilities] = useState<VoiceCapabilities | null>(null);
  const [sttMode, setSttModeState] = useState<SttEngineMode>(() => {
    const stored = readStoredSttMode();
    if (stored === 'cloud') return 'cloud';
    if (stored === 'browser' && isSpeechRecognitionSupported()) return 'browser';
    return isSpeechRecognitionSupported() ? 'browser' : 'cloud';
  });
  const [isListening, setIsListening] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState('');
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const [micLevel, setMicLevel] = useState(0);

  const setSttMode = useCallback((mode: SttEngineMode) => {
    setSttModeState(mode);
    saveStoredSttMode(mode);
    setVoiceError(null);
  }, []);

  // TTS controls
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [autoSendVoice, setAutoSendVoice] = useState(false);
  const [speechRate, setSpeechRate] = useState(1.0);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [selectedVoiceURI, setSelectedVoiceURI] = useState<string>('');
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speakingMessageId, setSpeakingMessageId] = useState<string | null>(null);

  const recognitionRef = useRef<any>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const recordedChunksRef = useRef<Blob[]>([]);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const meterRafRef = useRef<number | null>(null);
  const speechQueueRef = useRef<StreamingSpeechQueue | null>(null);

  const latestCallbacks = useRef({ onTranscriptUpdate, onAutoSendFinal, autoSendVoice, contextHint });
  latestCallbacks.current = { onTranscriptUpdate, onAutoSendFinal, autoSendVoice, contextHint };
  const capabilitiesRef = useRef<VoiceCapabilities | null>(null);
  capabilitiesRef.current = capabilities;

  // Fetch backend voice capabilities once
  useEffect(() => {
    api
      .getVoiceCapabilities()
      .then((caps) => {
        setCapabilities(caps);
        const stored = readStoredSttMode();
        if (!isSpeechRecognitionSupported() && caps.cloud_stt_available) {
          setSttMode('cloud');
        } else if (stored === 'cloud' && caps.cloud_stt_available) {
          setSttMode('cloud');
        }
      })
      .catch(() => {
        // Non-fatal: browser Web Speech still works locally
      });
  }, [setSttMode]);

  // Load synthesis voices + initialize SpeechQueue
  useEffect(() => {
    const q = new StreamingSpeechQueue({
      onStateChange: (active) => {
        setIsSpeaking(active);
        if (!active) setSpeakingMessageId(null);
      },
    });
    speechQueueRef.current = q;

    const refreshVoices = () => {
      if (!isSpeechSynthesisSupported()) return;
      const list = window.speechSynthesis.getVoices();
      if (list.length > 0) {
        const sorted = [...list].sort((a, b) => {
          const aEn = a.lang.toLowerCase().startsWith('en') ? 0 : 1;
          const bEn = b.lang.toLowerCase().startsWith('en') ? 0 : 1;
          return aEn - bEn || a.name.localeCompare(b.name);
        });
        setVoices(sorted);
        setSelectedVoiceURI((prev) => {
          if (prev) return prev;
          const preferred =
            sorted.find((v) => /natural|google|microsoft/i.test(v.name) && v.lang.startsWith('en')) ||
            sorted.find((v) => v.default && v.lang.startsWith('en')) ||
            sorted[0];
          if (preferred) {
            q.setVoiceURI(preferred.voiceURI);
            return preferred.voiceURI;
          }
          return '';
        });
      }
    };

    refreshVoices();
    if (isSpeechSynthesisSupported()) {
      window.speechSynthesis.onvoiceschanged = refreshVoices;
    }

    return () => {
      q.stop();
      if (isSpeechSynthesisSupported()) {
        window.speechSynthesis.onvoiceschanged = null;
      }
    };
  }, []);

  useEffect(() => {
    speechQueueRef.current?.setRate(speechRate);
  }, [speechRate]);

  useEffect(() => {
    speechQueueRef.current?.setVoiceURI(selectedVoiceURI);
  }, [selectedVoiceURI]);

  const stopMicMeterAndStream = useCallback(() => {
    if (meterRafRef.current !== null) {
      cancelAnimationFrame(meterRafRef.current);
      meterRafRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => undefined);
      audioCtxRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    setMicLevel(0);
  }, []);

  const stopSpeaking = useCallback(() => {
    speechQueueRef.current?.stop();
    setSpeakingMessageId(null);
  }, []);

  const speakMessage = useCallback(
    (msgKey: string, text: string) => {
      if (!isSpeechSynthesisSupported()) {
        setVoiceError('Text-to-Speech is not supported in this browser.');
        return;
      }
      if (speakingMessageId === msgKey && isSpeaking) {
        stopSpeaking();
        return;
      }
      setVoiceError(null);
      setSpeakingMessageId(msgKey);
      speechQueueRef.current?.speakAll(text);
    },
    [isSpeaking, speakingMessageId, stopSpeaking]
  );

  const beginStreamSpeech = useCallback((msgKey: string) => {
    speechQueueRef.current?.stop();
    setSpeakingMessageId(msgKey);
  }, []);

  const pushStreamSpeech = useCallback((rawSoFar: string, isFinal: boolean) => {
    speechQueueRef.current?.pushCumulativeText(rawSoFar, isFinal);
  }, []);

  const startCloudRecorder = useCallback(async () => {
    if (!isMediaRecorderSupported()) {
      setVoiceError('Audio recording is not supported in this browser.');
      return;
    }

    stopSpeaking(); // Barge-in
    setVoiceError(null);
    setInterimTranscript('');
    recordedChunksRef.current = [];

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;

      const preferredMime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'].find((m) =>
        MediaRecorder.isTypeSupported(m)
      );
      const recorder = preferredMime
        ? new MediaRecorder(stream, { mimeType: preferredMime })
        : new MediaRecorder(stream);

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          recordedChunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = async () => {
        const mime = recorder.mimeType || 'audio/webm';
        stopMicMeterAndStream();
        setIsListening(false);
        setVoiceNotice(null);

        const blob = new Blob(recordedChunksRef.current, { type: mime });
        recordedChunksRef.current = [];
        if (blob.size < 256) {
          setVoiceError('Recording was too short. Speak for at least 1 second before stopping.');
          return;
        }

        const ext = mime.includes('mp4') ? 'm4a' : mime.includes('ogg') ? 'ogg' : 'webm';
        setIsTranscribing(true);
        try {
          const result = await api.transcribeAudio(blob, `voice.${ext}`, {
            language: 'en',
            context_hint: latestCallbacks.current.contextHint,
          });
          const transcript = (result.transcript || '').trim();
          if (!transcript) {
            setVoiceError('No clear speech could be recognized in the recording.');
            return;
          }
          if (latestCallbacks.current.autoSendVoice && latestCallbacks.current.onAutoSendFinal) {
            latestCallbacks.current.onAutoSendFinal(transcript);
          } else {
            latestCallbacks.current.onTranscriptUpdate?.(transcript, true);
          }
        } catch (err: any) {
          setVoiceError(err?.message || 'Gemini audio transcription failed.');
        } finally {
          setIsTranscribing(false);
        }
      };

      // Live audio level meter + hands-free trailing silence auto-stop via AudioContext
      try {
        const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          audioCtxRef.current = ctx;
          const src = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 256;
          src.connect(analyser);
          const data = new Uint8Array(analyser.frequencyBinCount);
          let heardSpeech = false;
          let silenceStart = 0;

          const tick = () => {
            analyser.getByteFrequencyData(data);
            let sum = 0;
            for (let i = 0; i < data.length; i++) sum += data[i];
            const avg = sum / Math.max(1, data.length);
            setMicLevel(Math.min(1, avg / 75));

            if (latestCallbacks.current.autoSendVoice) {
              const now = performance.now();
              if (avg > 12) {
                heardSpeech = true;
                silenceStart = 0;
              } else if (heardSpeech && avg <= 6) {
                if (!silenceStart) silenceStart = now;
                else if (now - silenceStart > 2200 && recorder.state === 'recording') {
                  recorder.stop();
                  return;
                }
              }
            }
            meterRafRef.current = requestAnimationFrame(tick);
          };
          tick();
        }
      } catch {
        // Optional meter only
      }

      mediaRecorderRef.current = recorder;
      recorder.start(250);
      setIsListening(true);
    } catch (err: any) {
      stopMicMeterAndStream();
      setIsListening(false);
      const name = err?.name || '';
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
        setVoiceError('Microphone permission denied. Please allow mic access in browser site settings.');
      } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
        setVoiceError('No microphone device detected on this computer.');
      } else if (name === 'NotReadableError') {
        setVoiceError('Microphone is currently in use by another app.');
      } else {
        setVoiceError(err?.message || 'Could not access microphone.');
      }
    }
  }, [stopMicMeterAndStream, stopSpeaking]);

  const startBrowserRecognition = useCallback(() => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      if (isMediaRecorderSupported() && capabilitiesRef.current?.cloud_stt_available !== false) {
        setSttMode('cloud');
        setVoiceNotice('Using Gemini Audio (browser Live Mic unavailable here).');
        void startCloudRecorder();
        return;
      }
      setVoiceError('Live browser dictation is unavailable here. Try Gemini Audio mode.');
      return;
    }

    stopSpeaking(); // Barge-in: stop AI speaking when user talks
    setVoiceError(null);
    setVoiceNotice(null);
    setInterimTranscript('');

    const rec = new Ctor();
    rec.lang = 'en-US';
    rec.continuous = false;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    let finalAccum = '';
    let handedOffToCloud = false;

    rec.onstart = () => {
      setIsListening(true);
    };

    rec.onresult = (event: any) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const chunk = event.results[i][0]?.transcript || '';
        if (event.results[i].isFinal) {
          finalAccum = `${finalAccum} ${chunk}`.trim();
        } else {
          interim += chunk;
        }
      }
      const combined = `${finalAccum} ${interim}`.trim();
      setInterimTranscript(combined);
      latestCallbacks.current.onTranscriptUpdate?.(combined, false);
    };

    rec.onerror = (event: any) => {
      setIsListening(false);
      recognitionRef.current = null;
      const errCode = event?.error || 'unknown';
      const cloudAvailable = capabilitiesRef.current?.cloud_stt_available !== false;
      const recoverableViaCloud =
        errCode === 'network' ||
        errCode === 'service-not-allowed' ||
        errCode === 'language-not-supported';

      if (recoverableViaCloud && isMediaRecorderSupported() && cloudAvailable) {
        handedOffToCloud = true;
        setSttMode('cloud');
        setVoiceError(null);
        setVoiceNotice('Switched to Gemini Audio (browser Live Mic cannot reach Google speech service here).');
        void startCloudRecorder();
        return;
      }

      if (errCode === 'not-allowed') {
        setVoiceError('Microphone access was blocked. Allow microphone permission in browser settings and retry.');
      } else if (errCode === 'no-speech') {
        setVoiceError('No speech detected. Speak clearly closer to the mic and try again.');
      } else if (errCode === 'audio-capture') {
        setVoiceError('No active microphone detected. Connect a mic and try again.');
      } else if (errCode !== 'aborted') {
        setVoiceError(`Voice recognition error (${errCode}). Switch to Gemini Audio mode to record reliably.`);
      }
    };

    rec.onend = () => {
      if (handedOffToCloud) return;
      setIsListening(false);
      const cleaned = finalAccum.trim();
      setInterimTranscript('');
      if (cleaned) {
        if (latestCallbacks.current.autoSendVoice && latestCallbacks.current.onAutoSendFinal) {
          latestCallbacks.current.onAutoSendFinal(cleaned);
        } else {
          latestCallbacks.current.onTranscriptUpdate?.(cleaned, true);
        }
      }
    };

    recognitionRef.current = rec;
    try {
      rec.start();
    } catch (err: any) {
      setIsListening(false);
      if (isMediaRecorderSupported() && capabilitiesRef.current?.cloud_stt_available !== false) {
        setSttMode('cloud');
        setVoiceNotice('Switched to Gemini Audio.');
        void startCloudRecorder();
      } else {
        setVoiceError(err?.message || 'Could not start speech recognition.');
      }
    }
  }, [setSttMode, startCloudRecorder, stopSpeaking]);

  const stopListening = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop();
      } catch {
        // ignore
      }
      mediaRecorderRef.current = null;
    }
    setIsListening(false);
  }, []);

  const toggleListening = useCallback(() => {
    if (isListening) {
      stopListening();
      return;
    }
    if (sttMode === 'browser' && isSpeechRecognitionSupported()) {
      startBrowserRecognition();
    } else {
      void startCloudRecorder();
    }
  }, [isListening, sttMode, startBrowserRecognition, startCloudRecorder, stopListening]);

  // Cleanup everything on unmount
  useEffect(() => {
    return () => {
      stopListening();
      stopMicMeterAndStream();
      speechQueueRef.current?.stop();
    };
  }, [stopListening, stopMicMeterAndStream]);

  return {
    capabilities,
    sttMode,
    setSttMode,
    browserSttSupported: isSpeechRecognitionSupported(),
    cloudSttSupported: Boolean(capabilities?.cloud_stt_available) && isMediaRecorderSupported(),
    ttsSupported: isSpeechSynthesisSupported(),
    isListening,
    isTranscribing,
    interimTranscript,
    micLevel,
    voiceError,
    setVoiceError,
    voiceNotice,
    setVoiceNotice,
    autoSpeak,
    setAutoSpeak,
    autoSendVoice,
    setAutoSendVoice,
    speechRate,
    setSpeechRate,
    voices,
    selectedVoiceURI,
    setSelectedVoiceURI,
    isSpeaking,
    speakingMessageId,
    toggleListening,
    stopListening,
    speakMessage,
    beginStreamSpeech,
    pushStreamSpeech,
    stopSpeaking,
  };
}
