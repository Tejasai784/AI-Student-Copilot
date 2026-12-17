/**
 * Browser Voice Utilities: Markdown-to-speech sanitizer & sentence-chunked streaming SpeechSynthesis queue.
 */

export function getSpeechRecognitionCtor(): any | null {
  if (typeof window === 'undefined') return null;
  const w = window as any;
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function isSpeechRecognitionSupported(): boolean {
  return Boolean(getSpeechRecognitionCtor());
}

export function isSpeechSynthesisSupported(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined';
}

export function isMediaRecorderSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof navigator !== 'undefined' &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== 'undefined'
  );
}

/**
 * Strips Markdown symbols, code fences, URLs, and citation artifacts into crisp spoken prose.
 */
export function stripMarkdownForSpeech(raw: string): string {
  if (!raw) return '';
  let text = raw;

  // Replace multi-line fenced code blocks cleanly so code syntax isn't read verbatim
  text = text.replace(/```[a-zA-Z0-9_-]*\n[\s\S]*?```/g, ' Code snippet shown on screen. ');
  text = text.replace(/```[\s\S]*?```/g, ' Code snippet shown on screen. ');

  // Remove HTML tags if any
  text = text.replace(/<[^>]+>/g, ' ');

  // Markdown links [label](url) -> label
  text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|[^)]+)\)/g, '$1');

  // Bare URLs
  text = text.replace(/https?:\/\/[^\s)]+/g, '');

  // LaTeX display / inline delimiters
  text = text.replace(/\$\$([\s\S]*?)\$\$/g, ' $1 ');
  text = text.replace(/\$([^$]+)\$/g, ' $1 ');

  // Inline code backticks
  text = text.replace(/`([^`]+)`/g, '$1');

  // Headings (# Heading) -> Heading with period pause
  text = text.replace(/^#{1,6}\s+(.+)$/gm, '$1.');

  // Blockquotes & horizontal rules
  text = text.replace(/^>\s?/gm, '');
  text = text.replace(/^[-*_]{3,}$/gm, ' ');

  // Bullet / numbered list markers
  text = text.replace(/^\s*[-*+•]\s+/gm, '');
  text = text.replace(/^\s*\d+[.)]\s+/gm, '');

  // Bold/italic/strikethrough markers
  text = text.replace(/(\*\*\*|___)(.*?)\1/g, '$2');
  text = text.replace(/(\*\*|__)(.*?)\1/g, '$2');
  text = text.replace(/(\*|_)(.*?)\1/g, '$2');
  text = text.replace(/~~(.*?)~~/g, '$1');

  // Markdown table pipes -> commas
  text = text.replace(/\|/g, ', ');

  // Collapse whitespace
  text = text.replace(/\s+/g, ' ').trim();
  return text;
}

/**
 * Splits spoken text into utterance-friendly chunks (<= 240 chars when possible) ending on natural boundaries.
 */
export function splitIntoSpeakableSentences(
  text: string,
  maxChunkLen = 220
): string[] {
  const clean = stripMarkdownForSpeech(text);
  if (!clean) return [];

  // Split on sentence boundaries while keeping delimiters
  const roughParts = clean.split(/(?<=[.!?])\s+(?=[A-Z0-9"'(])/).filter(Boolean);
  const chunks: string[] = [];

  for (const part of roughParts) {
    if (part.length <= maxChunkLen) {
      chunks.push(part.trim());
      continue;
    }
    // Further split long sentences on commas/semicolons or word boundaries
    const words = part.split(/\s+/);
    let current = '';
    for (const w of words) {
      if ((current + ' ' + w).trim().length > maxChunkLen && current) {
        chunks.push(current.trim());
        current = w;
      } else {
        current = current ? `${current} ${w}` : w;
      }
    }
    if (current.trim()) chunks.push(current.trim());
  }

  return chunks;
}

export interface SpeechQueueCallbacks {
  onStateChange?: (speaking: boolean) => void;
}

export class StreamingSpeechQueue {
  private rate = 1.0;
  private voiceURI = '';
  private queue: string[] = [];
  private active = false;
  private tokenId = 0;
  private spokenSentCount = 0;
  private callbacks: SpeechQueueCallbacks;

  constructor(callbacks: SpeechQueueCallbacks = {}) {
    this.callbacks = callbacks;
  }

  setRate(rate: number) {
    this.rate = Math.min(2.0, Math.max(0.6, rate));
  }

  setVoiceURI(uri: string) {
    this.voiceURI = uri;
  }

  isSpeaking(): boolean {
    return this.active || this.queue.length > 0;
  }

  stop() {
    this.tokenId += 1;
    this.queue = [];
    this.active = false;
    this.spokenSentCount = 0;
    if (isSpeechSynthesisSupported()) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // ignore synthesis cancel edge cases
      }
    }
    this.callbacks.onStateChange?.(false);
  }

  speakAll(rawText: string) {
    this.stop();
    if (!isSpeechSynthesisSupported()) return;
    const chunks = splitIntoSpeakableSentences(rawText);
    if (chunks.length === 0) return;
    this.queue.push(...chunks);
    this.spokenSentCount = chunks.length;
    this.pump(this.tokenId);
  }

  /**
   * Feeds cumulative streamed text; speaks completed sentences immediately while buffering the trailing partial sentence.
   */
  pushCumulativeText(rawSoFar: string, isFinal: boolean) {
    if (!isSpeechSynthesisSupported()) return;
    const allChunks = splitIntoSpeakableSentences(rawSoFar);
    if (allChunks.length === 0) return;

    // Leave last chunk unqueued until terminated cleanly or final flush arrives
    const limit = isFinal ? allChunks.length : Math.max(0, allChunks.length - 1);
    if (limit <= this.spokenSentCount) return;

    const newlyCompleted = allChunks.slice(this.spokenSentCount, limit);
    this.spokenSentCount = limit;
    if (newlyCompleted.length > 0) {
      this.queue.push(...newlyCompleted);
      if (!this.active) {
        this.pump(this.tokenId);
      }
    }
  }

  private pump(expectedToken: number) {
    if (expectedToken !== this.tokenId || !isSpeechSynthesisSupported()) return;
    if (this.queue.length === 0) {
      this.active = false;
      this.callbacks.onStateChange?.(false);
      return;
    }

    const nextText = this.queue.shift()!;
    this.active = true;
    this.callbacks.onStateChange?.(true);

    const utterance = new SpeechSynthesisUtterance(nextText);
    utterance.rate = this.rate;
    utterance.pitch = 1.0;

    if (this.voiceURI) {
      const matched = window.speechSynthesis.getVoices().find((v) => v.voiceURI === this.voiceURI);
      if (matched) utterance.voice = matched;
    }

    const advance = () => {
      if (expectedToken !== this.tokenId) return;
      this.pump(expectedToken);
    };

    utterance.onend = advance;
    utterance.onerror = advance;

    try {
      window.speechSynthesis.speak(utterance);
    } catch {
      this.stop();
    }
  }
}
