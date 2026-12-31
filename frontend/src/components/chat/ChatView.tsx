import React, { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import * as Popover from '@radix-ui/react-popover';
import * as Dialog from '@radix-ui/react-dialog';
import {
  Send,
  Square,
  Plus,
  Trash2,
  Edit2,
  FileText,
  Globe,
  Sparkles,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  BookOpen,
  Check,
  AlertCircle,
  Clock,
  Activity,
  Layers,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  Radio,
  Loader2,
  Paperclip,
  Image as ImageIcon,
  Upload,
  Copy,
  RotateCcw,
  MessageSquare,
  X,
  Award,
} from 'lucide-react';
import { api } from '../../lib/api';
import { streamChat } from '../../lib/streaming';
import { useVoiceAssistant } from '../../hooks/useVoiceAssistant';
import {
  AgentTimelineEvent,
  AgentToolCallSummary,
  Conversation,
  Message,
  CitationItem,
  Subject,
  ChatAttachmentItem,
} from '../../types';
import { MarkdownContent, normalizeTutorMarkdown } from '../ui/MarkdownContent';
import { AgentApprovalCard } from './AgentApprovalCard';
import {
  StagedAttachment,
  StagedAttachmentsBar,
  MessageAttachmentsGrid,
  ImageLightboxModal,
} from './ChatAttachmentPreview';

const IMAGE_ACCEPT = 'image/png,image/jpeg,image/webp,image/gif,.png,.jpg,.jpeg,.webp,.gif';
const DOC_ACCEPT = '.pdf,.docx,.txt,.md,.csv,.json';
const MAX_ATTACHMENTS = 5;
const IMAGE_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.gif']);

function isImageFile(file: File): boolean {
  if (file.type && file.type.startsWith('image/')) return true;
  const dot = file.name.lastIndexOf('.');
  if (dot >= 0) {
    return IMAGE_EXTENSIONS.has(file.name.slice(dot).toLowerCase());
  }
  return false;
}

function isSafeHttpUrl(url?: string): boolean {
  return Boolean(url && /^https?:\/\//i.test(url.trim()));
}

function getSourceDisplayTitle(c: CitationItem): string {
  return c.title || c.document_name || (c as any).filename || c.domain || 'Study Source';
}

interface ChatViewProps {
  initialTopic?: string;
  onInitialTopicConsumed?: () => void;
  onStartFocusedPractice?: (topicName: string) => void;
  onNavigate?: (tab: string) => void;
}

function hydrateAgentFields(m: Message): Message {
  if (!m.tool_calls_json) return m;
  try {
    const parsed = JSON.parse(m.tool_calls_json);
    if (parsed && typeof parsed === 'object' && parsed.agent_v3) {
      return {
        ...m,
        agent_run_id: parsed.agent_run_id,
        lifecycle_state: parsed.lifecycle_state,
        approval_required: Boolean(parsed.approval_required),
        approval_id: parsed.approval_id,
        approval_summary: parsed.approval_summary,
        affected_utilities: parsed.affected_utilities,
        approval_preview: parsed.approval_preview,
        verification: parsed.verification,
        tool_calls: parsed.tool_calls,
      };
    }
  } catch {
    // ignore invalid metadata json
  }
  return m;
}

export const ChatView: React.FC<ChatViewProps> = ({
  initialTopic,
  onInitialTopicConsumed,
  onStartFocusedPractice,
  onNavigate,
}) => {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputQuestion, setInputQuestion] = useState('');
  const [style, setStyle] = useState('Simple explanation');
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | undefined>(undefined);
  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);
  const [regeneratingMsgId, setRegeneratingMsgId] = useState<number | null>(null);
  const [pendingTopicContext, setPendingTopicContext] = useState<string | null>(null);
  const [lastFailedRequest, setLastFailedRequest] = useState<{
    question: string;
    attachmentIds: string[];
  } | null>(null);

  // Streaming State
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamStage, setStreamStage] = useState<string>('');
  const [streamTokens, setStreamTokens] = useState<string>('');
  const [streamSources, setStreamSources] = useState<CitationItem[]>([]);
  const [streamProviderNotice, setStreamProviderNotice] = useState<string | null>(null);
  const [chatError, setChatError] = useState<string | null>(null);
  const [expandedTraceId, setExpandedTraceId] = useState<number | null>(null);
  const [liveAgentEvents, setLiveAgentEvents] = useState<AgentTimelineEvent[]>([]);

  // Citations Drawer
  const [selectedCitations, setSelectedCitations] = useState<CitationItem[] | null>(null);

  // Attachments State (Images & Documents)
  const [stagedAttachments, setStagedAttachments] = useState<StagedAttachment[]>([]);
  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const [isDraggingOver, setIsDraggingOver] = useState(false);
  const [lightboxImage, setLightboxImage] = useState<{ url: string; title: string } | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);
  const activeConvIdRef = useRef<number | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const sendFnRef = useRef<(overrideText?: string) => void>(() => {});
  const autoSpeakRef = useRef(false);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const docInputRef = useRef<HTMLInputElement>(null);
  const attachMenuRef = useRef<HTMLDivElement>(null);
  const dragDepthRef = useRef(0);

  const activeSubjectName = subjects.find((s) => s.id === selectedSubjectId)?.name;

  const voice = useVoiceAssistant({
    contextHint: activeSubjectName || 'Computer Science and Academic Studies',
    onTranscriptUpdate: (text, isFinal) => {
      if (isFinal) {
        setInputQuestion((prev) => {
          const base = prev.trim();
          if (!base) return text;
          if (base.endsWith(text)) return base;
          return `${base} ${text}`;
        });
      }
    },
    onAutoSendFinal: (finalText) => {
      sendFnRef.current(finalText);
    },
  });

  autoSpeakRef.current = voice.autoSpeak;

  // Load conversations, subjects, and handle Quick-Ask handoff from Dashboard Bento card
  useEffect(() => {
    const pending = sessionStorage.getItem('asip_pending_chat_prompt');
    if (pending && pending.trim()) {
      sessionStorage.removeItem('asip_pending_chat_prompt');
      const clean = pending.trim();
      setInputQuestion(clean);
      // Load subjects & conversations without overriding the fresh prompt screen
      api.getConversations().then(setConversations).catch(() => []);
      api.getSubjects().then(setSubjects).catch(() => []);
      setTimeout(() => {
        sendFnRef.current(clean);
      }, 120);
      return;
    }
    loadConversations();
    api.getSubjects().then(setSubjects).catch(() => []);
  }, []);

  useEffect(() => {
    activeConvIdRef.current = activeConvId;
  }, [activeConvId]);

  const loadConversations = async (skipAutoSelect = false) => {
    try {
      const list = await api.getConversations();
      setConversations(list);
      if (!skipAutoSelect && list.length > 0 && !activeConvIdRef.current) {
        selectConversation(list[0].id);
      }
    } catch {
      // ignore
    }
  };

  const selectConversation = async (id: number) => {
    activeConvIdRef.current = id;
    setActiveConvId(id);
    try {
      const history = await api.getMessages(id);
      setMessages(history.map(hydrateAgentFields));
      setStreamTokens('');
      setStreamSources([]);
      setStreamProviderNotice(null);
      setLiveAgentEvents([]);
    } catch {
      setMessages([]);
    }
  };

  const createNewChat = async () => {
    try {
      const newConv = await api.createConversation('New Academic Chat', selectedSubjectId);
      setConversations((prev) => [newConv, ...prev]);
      activeConvIdRef.current = newConv.id;
      setActiveConvId(newConv.id);
      setMessages([]);
      setStreamTokens('');
    } catch (err) {
      console.error('Could not create conversation:', err);
    }
  };

  const deleteCurrentChat = async (id: number) => {
    if (!confirm('Are you sure you want to delete this conversation?')) return;
    try {
      await api.deleteConversation(id);
      const remaining = conversations.filter((c) => c.id !== id);
      setConversations(remaining);
      if (remaining.length > 0) {
        selectConversation(remaining[0].id);
      } else {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (err) {
      console.error('Failed to delete chat:', err);
    }
  };

  // Close attach popover when clicking outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (attachMenuRef.current && !attachMenuRef.current.contains(e.target as Node)) {
        setAttachMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Scroll to bottom when messages update
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamTokens]);

  const queueFilesForUpload = async (fileList: File[]) => {
    if (!fileList || fileList.length === 0) return;
    setChatError(null);
    setAttachMenuOpen(false);

    const remainingSlots = MAX_ATTACHMENTS - stagedAttachments.length;
    if (remainingSlots <= 0) {
      setChatError(`You can attach up to ${MAX_ATTACHMENTS} files per message.`);
      return;
    }

    const toProcess = fileList.slice(0, remainingSlots);
    if (fileList.length > remainingSlots) {
      setChatError(`Only the first ${remainingSlots} file(s) were added (max ${MAX_ATTACHMENTS} per message).`);
    }

    const newStaged: StagedAttachment[] = toProcess.map((file, idx) => {
      const img = isImageFile(file);
      return {
        localId: `${Date.now()}_${idx}_${Math.random().toString(36).slice(2, 7)}`,
        file,
        kind: img ? 'image' : 'document',
        localPreviewUrl: img ? URL.createObjectURL(file) : undefined,
        uploading: true,
      };
    });

    setStagedAttachments((prev) => [...prev, ...newStaged]);

    await Promise.all(
      newStaged.map(async (entry) => {
        try {
          const uploaded = await api.uploadChatAttachment(entry.file);
          setStagedAttachments((prev) =>
            prev.map((s) =>
              s.localId === entry.localId
                ? { ...s, uploading: false, uploaded, kind: uploaded.kind, error: undefined }
                : s
            )
          );
        } catch (err: any) {
          setStagedAttachments((prev) =>
            prev.map((s) =>
              s.localId === entry.localId
                ? { ...s, uploading: false, error: err?.message || 'Upload failed' }
                : s
            )
          );
        }
      })
    );
  };

  const handleRemoveStaged = (localId: string) => {
    const target = stagedAttachments.find((s) => s.localId === localId);
    if (target?.localPreviewUrl) {
      URL.revokeObjectURL(target.localPreviewUrl);
    }
    if (target?.uploaded?.id) {
      api.deleteChatAttachment(target.uploaded.id).catch(() => {});
    }
    setStagedAttachments((prev) => prev.filter((s) => s.localId !== localId));
  };

  const handleTextareaPaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    const pastedFiles: File[] = [];
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      if (item.kind === 'file') {
        const f = item.getAsFile();
        if (f) {
          const ext = f.type.split('/')[1] || 'png';
          const named =
            f.name && f.name !== 'image.png'
              ? f
              : new File([f], `screenshot_${Date.now()}.${ext === 'jpeg' ? 'jpg' : ext}`, {
                  type: f.type || 'image/png',
                });
          pastedFiles.push(named);
        }
      }
    }
    if (pastedFiles.length > 0) {
      e.preventDefault();
      void queueFilesForUpload(pastedFiles);
    }
  };

  const handleDragEnter = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.dataTransfer?.types?.includes('Files')) {
      dragDepthRef.current += 1;
      setIsDraggingOver(true);
    }
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) setIsDraggingOver(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    dragDepthRef.current = 0;
    setIsDraggingOver(false);
    const files = Array.from(e.dataTransfer?.files || []);
    if (files.length > 0) {
      void queueFilesForUpload(files);
    }
  };

  const hasUploadingAttachments = stagedAttachments.some((a) => a.uploading);
  const readyAttachments: ChatAttachmentItem[] = stagedAttachments
    .filter((a) => a.uploaded && !a.error)
    .map((a) => a.uploaded!);

  // Handle weak-topic remediation handoff (prefills composer for student confirmation before sending)
  useEffect(() => {
    if (initialTopic && initialTopic.trim()) {
      const clean = initialTopic.trim();
      setPendingTopicContext(clean);
      setInputQuestion(
        `Explain "${clean}" clearly with key concepts, an example, and likely exam points.`
      );
      onInitialTopicConsumed?.();
    }
  }, [initialTopic]);

  const handleCopyMessage = async (msgId: string, content: string) => {
    try {
      await navigator.clipboard.writeText(normalizeTutorMarkdown(content));
      setCopiedMsgId(msgId);
      setTimeout(() => setCopiedMsgId((cur) => (cur === msgId ? null : cur)), 1800);
    } catch {
      // Clipboard API unavailable
    }
  };

  const handleRegenerateResponse = (assistantMsgIndex: number, assistantMsgId: number) => {
    if (isStreaming || regeneratingMsgId !== null) return;
    // Walk backward from the assistant message to find the student's prompt
    let sourceUserMsg: Message | null = null;
    for (let i = assistantMsgIndex - 1; i >= 0; i--) {
      if (messages[i]?.role === 'user') {
        sourceUserMsg = messages[i];
        break;
      }
    }
    if (!sourceUserMsg) return;
    setRegeneratingMsgId(assistantMsgId);
    const attIds = (sourceUserMsg.attachments || []).map((a) => a.id);
    void handleSend(sourceUserMsg.content, attIds).finally(() => {
      setRegeneratingMsgId(null);
    });
  };

  const handleSend = async (overrideText?: string, overrideAttachmentIds?: string[]) => {
    if (isStreaming || hasUploadingAttachments) return;
    const rawQ = (overrideText ?? inputQuestion).trim();
    const attachmentIds = overrideAttachmentIds ?? readyAttachments.map((a) => a.id);
    if (!rawQ && attachmentIds.length === 0) return;

    const q =
      rawQ ||
      `Please analyze the attached file(s): ${readyAttachments
        .map((a) => a.filename)
        .slice(0, 2)
        .join(', ')}`;

    // Capture optimistic attachment metadata and release local previews only when using staged tray
    const sentAttachments = overrideAttachmentIds ? [] : [...readyAttachments];
    if (!overrideAttachmentIds) {
      stagedAttachments.forEach((s) => {
        if (s.localPreviewUrl) URL.revokeObjectURL(s.localPreviewUrl);
      });
      setStagedAttachments([]);
    }

    voice.stopSpeaking();
    setChatError(null);
    setLastFailedRequest(null);
    if (overrideText === undefined) {
      setInputQuestion('');
    }
    setIsStreaming(true);
    setStreamTokens('');
    setStreamSources([]);
    setStreamStage(
      sentAttachments.length > 0 ? 'Reading attached files...' : 'Initializing tutor...'
    );
    setStreamProviderNotice(null);

    if (autoSpeakRef.current) {
      voice.beginStreamSpeech('streaming-active');
    }

    // Create optimistic user message
    const currentConvId = activeConvIdRef.current ?? activeConvId ?? undefined;
    const tempUserMsg: Message = {
      id: Date.now(),
      conversation_id: currentConvId || 0,
      role: 'user',
      content: q,
      attachments: sentAttachments,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    const abortCtrl = new AbortController();
    abortControllerRef.current = abortCtrl;

    let accumulatedTokens = '';
    let accumulatedSources: CitationItem[] = [];
    const collectedTimeline: AgentTimelineEvent[] = [];
    setLiveAgentEvents([]);

    try {
      await streamChat(
        {
          question: q,
          subjectId: selectedSubjectId,
          style: style,
          conversationId: currentConvId,
          attachmentIds: attachmentIds,
        },
        {
          onStatus: (stage, msg, provider, model) => {
            setStreamStage(msg || `Stage: ${stage}`);
          },
          onAgentEvent: (eventType, data) => {
            const ev: AgentTimelineEvent = {
              type: eventType,
              state: data?.state,
              tool: data?.tool,
              ok: data?.ok,
              message: data?.summary || data?.error || undefined,
              timestamp: new Date().toLocaleTimeString(),
            };
            collectedTimeline.push(ev);
            setLiveAgentEvents([...collectedTimeline]);
            if (eventType === 'tool_call_started' && data?.tool) {
              setStreamStage(`Running tool: ${data.tool}...`);
            } else if (data?.state) {
              setStreamStage(`Agent State: ${data.state}`);
            }
          },
          onSources: (sources) => {
            accumulatedSources = sources;
            setStreamSources(sources);
          },
          onToken: (text) => {
            accumulatedTokens += text;
            setStreamTokens(accumulatedTokens);
            if (autoSpeakRef.current) {
              voice.pushStreamSpeech(accumulatedTokens, false);
            }
          },
          onProviderSwitch: (fromP, toP, reason) => {
            setStreamProviderNotice(`Model adjusted: switched from ${fromP} to ${toP} (${reason})`);
            accumulatedTokens = ''; // Reset partial text per Amendment 4
            setStreamTokens('');
            if (autoSpeakRef.current) {
              voice.beginStreamSpeech('streaming-active');
            }
          },
          onDone: (info) => {
            if (!activeConvIdRef.current && info.conversationId) {
              activeConvIdRef.current = info.conversationId;
              setActiveConvId(info.conversationId);
              void loadConversations(true);
            } else {
              void loadConversations(true);
            }
            const msgId = info.messageId || Date.now();
            // Add permanent assistant message
            const assistantMsg: Message = {
              id: msgId,
              conversation_id: info.conversationId,
              role: 'assistant',
              content: accumulatedTokens,
              agent_name: info.modelUsed,
              created_at: new Date().toISOString(),
              citations: accumulatedSources,
              agent_run_id: info.runId,
              lifecycle_state: info.lifecycleState,
              approval_required: info.approvalRequired,
              approval_id: info.approvalId,
              affected_utilities: info.affectedUtilities,
              approval_preview: info.approvalPreview,
              verification: info.verification,
              tool_calls: info.toolCalls as AgentToolCallSummary[] | undefined,
              timeline: collectedTimeline.length ? [...collectedTimeline] : undefined,
            };
            setMessages((prev) => [...prev, assistantMsg]);
            setStreamTokens('');
            setStreamSources([]);
            setLiveAgentEvents([]);
            if (autoSpeakRef.current && accumulatedTokens.trim()) {
              voice.pushStreamSpeech(accumulatedTokens, true);
            }
          },
          onError: async (err) => {
            console.error('Stream error, attempting direct chat API fallback:', err);
            try {
              setStreamStage('Contacting academic tutor directly...');
              const directResp: any = await api.askQuestion({
                question: q,
                subject_id: selectedSubjectId,
                style: style,
                conversation_id: activeConvIdRef.current ?? activeConvId ?? undefined,
                attachment_ids: attachmentIds,
              });
              if (!activeConvIdRef.current && directResp.conversation_id) {
                activeConvIdRef.current = directResp.conversation_id;
                setActiveConvId(directResp.conversation_id);
                void loadConversations(true);
              }
              const msgId = Date.now();
              const assistantMsg: Message = {
                id: msgId,
                conversation_id: directResp.conversation_id,
                role: 'assistant',
                content: directResp.answer,
                agent_name: directResp.model_used,
                created_at: new Date().toISOString(),
                citations: directResp.citations || [],
                agent_run_id: directResp.agent_run_id,
                lifecycle_state: directResp.lifecycle_state,
                approval_required: directResp.approval_required,
                approval_id: directResp.approval_id,
                approval_summary: directResp.approval_summary,
                affected_utilities: directResp.affected_utilities,
                approval_preview: directResp.approval_preview,
                tool_calls: directResp.tool_calls,
              };
              setMessages((prev) => [...prev, assistantMsg]);
              setStreamTokens('');
              if (autoSpeakRef.current && directResp.answer) {
                voice.speakMessage(String(msgId), directResp.answer);
              }
            } catch (fallbackErr: any) {
              console.error('Direct chat API also failed:', fallbackErr);
              setLastFailedRequest({ question: q, attachmentIds });
              setChatError(fallbackErr?.message || 'Unable to reach AI Tutor service.');
            }
          },
        },
        abortCtrl.signal
      );
    } catch {
      // handled in callbacks
    } finally {
      setIsStreaming(false);
      setStreamStage('');
      setStreamSources([]);
      abortControllerRef.current = null;
    }
  };

  sendFnRef.current = (txt?: string) => {
    void handleSend(txt);
  };

  const handleStop = () => {
    voice.stopSpeaking();
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsStreaming(false);
      setStreamStage('');
    }
  };

  const isEmptyChat = messages.length === 0 && !isStreaming;

  const composerContent = (
    <div className="w-full max-w-reading mx-auto space-y-2">
      {/* Voice Status / Error Strip */}
      {(voice.isListening || voice.isTranscribing || voice.voiceNotice || voice.voiceError || chatError) && (
        <div
          className={`px-3 py-2 rounded-lg text-xs flex items-center justify-between gap-2 border ${
            voice.voiceError || chatError
              ? 'bg-weak-rose/10 border-weak-rose/30 text-weak-rose'
              : 'bg-focus/10 border-focus/30 text-focus'
          }`}
        >
          <div className="flex items-center gap-2 min-w-0">
            {voice.isListening ? (
              <>
                <span className="h-2.5 w-2.5 rounded-full bg-weak-rose animate-ping flex-shrink-0" />
                <span className="font-semibold flex-shrink-0">
                  {voice.sttMode === 'cloud'
                    ? 'Recording via Gemini Audio — speak now...'
                    : 'Listening live...'}
                </span>
                {voice.interimTranscript && (
                  <span className="truncate italic text-ink">{voice.interimTranscript}</span>
                )}
                {voice.sttMode === 'cloud' && (
                  <div className="w-20 h-1.5 rounded-full bg-border overflow-hidden flex-shrink-0">
                    <div
                      className="h-full bg-focus transition-all duration-75"
                      style={{ width: `${Math.round(voice.micLevel * 100)}%` }}
                    />
                  </div>
                )}
              </>
            ) : voice.isTranscribing ? (
              <>
                <Loader2 size={14} className="animate-spin flex-shrink-0" />
                <span>Transcribing voice with Gemini Audio...</span>
              </>
            ) : (
              <>
                <AlertCircle size={14} className="flex-shrink-0" />
                <span>{voice.voiceError || chatError || voice.voiceNotice}</span>
              </>
            )}
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            {voice.isListening && (
              <button
                type="button"
                onClick={voice.stopListening}
                className="px-2.5 py-1 rounded-md bg-focus text-white text-[11px] font-semibold hover:bg-focus-hover transition-colors"
              >
                {voice.sttMode === 'cloud' ? 'Done & Transcribe' : 'Stop'}
              </button>
            )}
            {!voice.isListening && chatError && lastFailedRequest && (
              <button
                type="button"
                onClick={() => {
                  const retryReq = lastFailedRequest;
                  setChatError(null);
                  setLastFailedRequest(null);
                  void handleSend(retryReq.question, retryReq.attachmentIds);
                }}
                className="px-2.5 py-0.5 rounded-md bg-weak/20 hover:bg-weak/30 text-weak text-[11px] font-semibold transition-colors"
              >
                Retry
              </button>
            )}
            {!voice.isListening && (voice.voiceError || chatError || voice.voiceNotice) && (
              <button
                type="button"
                onClick={() => {
                  voice.setVoiceError(null);
                  voice.setVoiceNotice(null);
                  setChatError(null);
                  setLastFailedRequest(null);
                }}
                className="text-[11px] font-semibold underline"
              >
                Dismiss
              </button>
            )}
          </div>
        </div>
      )}

      {/* Staged Image & Document Attachments Preview Tray */}
      <StagedAttachmentsBar
        items={stagedAttachments}
        onRemove={handleRemoveStaged}
        onPreviewImage={(url, title) => setLightboxImage({ url, title })}
      />

      {/* Hidden file inputs for Images & Documents */}
      <input
        ref={imageInputRef}
        type="file"
        accept={IMAGE_ACCEPT}
        multiple
        className="hidden"
        onChange={(e) => {
          const files = Array.from(e.target.files || []);
          e.target.value = '';
          void queueFilesForUpload(files);
        }}
      />
      <input
        ref={docInputRef}
        type="file"
        accept={DOC_ACCEPT}
        multiple
        className="hidden"
        onChange={(e) => {
          const files = Array.from(e.target.files || []);
          e.target.value = '';
          void queueFilesForUpload(files);
        }}
      />

      <div
        className={`relative flex items-center rounded-2xl transition-all ${
          isEmptyChat
            ? 'glass-surface-strong border border-focus/40 focus-within:border-focus focus-within:ring-2 focus-within:ring-focus/20 shadow-[0_8px_40px_-14px_rgba(20,184,166,0.3)]'
            : 'glass-surface border border-border focus-within:border-focus focus-within:ring-1 focus-within:ring-focus shadow-md'
        }`}
      >
        {/* Accessible Radix UI Popover Attach Button & Menu (Images & Documents) */}
        <div ref={attachMenuRef} className="absolute left-2.5 flex items-center z-10">
          <Popover.Root open={attachMenuOpen} onOpenChange={setAttachMenuOpen}>
            <Popover.Trigger asChild>
              <button
                type="button"
                disabled={isStreaming || stagedAttachments.length >= MAX_ATTACHMENTS}
                title="Attach images or documents"
                aria-label="Attach images or documents"
                className={`p-2 rounded-lg transition-colors ${
                  attachMenuOpen || readyAttachments.length > 0
                    ? 'bg-focus/15 text-focus'
                    : 'bg-surface-muted/80 hover:bg-border text-ink-muted hover:text-ink disabled:opacity-40'
                }`}
              >
                <Paperclip size={16} />
              </button>
            </Popover.Trigger>
            <Popover.Portal>
              <Popover.Content
                side={isEmptyChat ? 'bottom' : 'top'}
                align="start"
                sideOffset={10}
                className="w-64 rounded-2xl glass-surface-strong border border-border shadow-2xl p-1.5 space-y-1 z-50 focus:outline-none"
              >
                <button
                  type="button"
                  onClick={() => {
                    setAttachMenuOpen(false);
                    imageInputRef.current?.click();
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl hover:bg-surface-muted/80 text-left transition-colors"
                >
                  <div className="h-8 w-8 rounded-lg bg-focus/12 text-focus flex items-center justify-center flex-shrink-0">
                    <ImageIcon size={16} />
                  </div>
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-ink">Attach Images</p>
                    <p className="text-[10px] text-ink-muted">PNG, JPG, WEBP, GIF · multiple, 10MB</p>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setAttachMenuOpen(false);
                    docInputRef.current?.click();
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl hover:bg-surface-muted/80 text-left transition-colors"
                >
                  <div className="h-8 w-8 rounded-lg bg-spark/12 text-spark flex items-center justify-center flex-shrink-0">
                    <FileText size={16} />
                  </div>
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-ink">Attach Documents</p>
                    <p className="text-[10px] text-ink-muted">PDF, DOCX, TXT, MD, CSV</p>
                  </div>
                </button>
              </Popover.Content>
            </Popover.Portal>
          </Popover.Root>
        </div>

        <textarea
          value={inputQuestion}
          onChange={(e) => setInputQuestion(e.target.value)}
          onPaste={handleTextareaPaste}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              handleSend();
            }
          }}
          rows={isEmptyChat ? 2 : 1}
          placeholder={
            readyAttachments.length > 0
              ? 'Ask a question about your attached file(s)...'
              : 'Ask your AI Academic Tutor, attach images/files, or paste a screenshot...'
          }
          className={`w-full pr-28 bg-transparent text-sm text-ink placeholder:text-ink-muted/75 focus:outline-none resize-none font-sans ${
            isEmptyChat ? 'py-4 pl-14' : 'py-3.5 pl-12'
          }`}
        />

        <div className="absolute right-2.5 flex items-center gap-1.5">
          <button
            type="button"
            onClick={voice.toggleListening}
            disabled={isStreaming || voice.isTranscribing}
            title={
              voice.isListening
                ? 'Stop voice recording'
                : `Speak your question (${voice.sttMode === 'cloud' ? 'Gemini Audio' : 'Browser Live Mic'})`
            }
            className={`p-2 rounded-lg transition-colors ${
              voice.isListening
                ? 'bg-weak-rose text-white animate-pulse'
                : 'bg-surface-muted hover:bg-border text-ink-muted hover:text-ink disabled:opacity-40'
            }`}
          >
            {voice.isTranscribing ? (
              <Loader2 size={16} className="animate-spin" />
            ) : voice.isListening ? (
              <MicOff size={16} />
            ) : (
              <Mic size={16} />
            )}
          </button>

          {isStreaming ? (
            <button
              onClick={handleStop}
              className="p-2 rounded-lg bg-weak hover:bg-weak/90 text-white transition-colors"
              title="Stop generation"
            >
              <Square size={16} />
            </button>
          ) : (
            <button
              onClick={() => handleSend()}
              disabled={(!inputQuestion.trim() && readyAttachments.length === 0) || hasUploadingAttachments}
              className="p-2 rounded-lg bg-focus hover:bg-focus-hover disabled:opacity-40 disabled:hover:bg-focus text-white transition-colors"
              title="Send message"
            >
              <Send size={16} />
            </button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted px-1">
        <span>
          <kbd className="font-mono bg-surface border border-border px-1 rounded">Enter</kbd> to send ·{' '}
          <kbd className="font-mono bg-surface border border-border px-1 rounded">Ctrl+V</kbd> paste screenshot · Drag &amp; drop up to {MAX_ATTACHMENTS} files
        </span>
        <span className="hidden sm:inline">Grounded on course &amp; attached files</span>
      </div>
    </div>
  );

  return (
    <div className="flex h-full w-full overflow-hidden bg-transparent">
      {/* 1. Conversations Sidebar Drawer (Desktop Glass/Linear) */}
      <div className="hidden lg:flex flex-col w-64 border-r glass-surface p-3 space-y-3">
        <button
          onClick={createNewChat}
          className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-focus hover:bg-focus-hover text-white font-semibold text-xs shadow-sm transition-all"
        >
          <Plus size={15} />
          <span>New Study Chat</span>
        </button>

        <div className="text-[10px] font-mono font-semibold tracking-[0.12em] text-ink-muted/70 uppercase px-2 pt-2">
          Recent Discussions
        </div>

        <div className="flex-1 overflow-y-auto space-y-1">
          {conversations.map((c) => (
            <div
              key={c.id}
              onClick={() => selectConversation(c.id)}
              className={`group flex items-center justify-between p-2.5 rounded-lg text-xs cursor-pointer transition-colors ${
                activeConvId === c.id
                  ? 'bg-focus/15 text-focus font-semibold'
                  : 'text-ink-muted hover:bg-surface-muted hover:text-ink'
              }`}
            >
              <div className="flex items-center gap-2 overflow-hidden">
                <FileText size={14} className="flex-shrink-0" />
                <span className="truncate">{c.title || 'Conversation'}</span>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  deleteCurrentChat(c.id);
                }}
                className="opacity-0 group-hover:opacity-100 p-1 rounded hover:text-weak transition-opacity"
              >
                <Trash2 size={13} />
              </button>
            </div>
          ))}
          {conversations.length === 0 && (
            <p className="text-xs text-ink-muted text-center py-6">No saved chats yet.</p>
          )}
        </div>
      </div>

      {/* 2. Main Chat Reading Column (~720px) */}
      <div
        className="relative flex-1 flex flex-col h-full overflow-hidden"
        onDragEnter={handleDragEnter}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        {/* Drag-and-drop overlay */}
        {isDraggingOver && (
          <div className="absolute inset-0 z-40 bg-canvas/85 backdrop-blur-sm border-2 border-dashed border-focus rounded-xl m-2 flex flex-col items-center justify-center gap-2 pointer-events-none">
            <div className="h-14 w-14 rounded-2xl bg-focus/15 text-focus flex items-center justify-center">
              <Upload size={28} />
            </div>
            <p className="font-heading font-bold text-base text-ink">Drop images or documents here</p>
            <p className="text-xs text-ink-muted">PNG, JPG, WEBP, GIF, PDF, DOCX, TXT, MD, CSV, JSON</p>
          </div>
        )}
      {/* Top Control Bar + Voice Assistant Toolbar (Frosted Glass) */}
        <div className="border-b glass-surface px-4 py-2 flex flex-wrap items-center justify-between gap-2 flex-shrink-0">
          <div className="flex flex-wrap items-center gap-2.5">
            {/* Mobile Conversation History Drawer Trigger (< lg) */}
            <button
              type="button"
              onClick={() => setMobileHistoryOpen(true)}
              className="lg:hidden flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-border bg-canvas hover:border-focus/40 text-xs font-semibold text-ink transition-colors"
              aria-label="Open chat history"
            >
              <MessageSquare size={14} className="text-focus" />
              <span>Chats</span>
            </button>

            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-ink-muted">Subject:</span>
              <select
                value={selectedSubjectId || ''}
                onChange={(e) => setSelectedSubjectId(e.target.value ? Number(e.target.value) : undefined)}
                className="text-xs rounded-md bg-canvas border border-border px-2.5 py-1 text-ink focus:outline-none focus:border-focus"
              >
                <option value="">All Subjects</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-ink-muted">Mode:</span>
              <select
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                className="text-xs rounded-md bg-canvas border border-border px-2.5 py-1 text-ink focus:outline-none focus:border-focus"
              >
                <option value="Simple explanation">Simple explanation</option>
                <option value="Detailed explanation">Detailed explanation</option>
                <option value="2-mark answer">2-Mark Exam Answer</option>
                <option value="5-mark answer">5-Mark Exam Answer</option>
                <option value="10-mark answer">10-Mark Exam Answer</option>
                <option value="With examples">With Examples</option>
              </select>
            </div>
          </div>

          {/* Voice Assistant Controls */}
          <div className="flex flex-wrap items-center gap-2">
            {/* STT Engine Switcher */}
            <div className="flex items-center rounded-lg border border-border bg-canvas p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => voice.setSttMode('browser')}
                disabled={!voice.browserSttSupported}
                title={
                  voice.browserSttSupported
                    ? 'Low-latency live browser dictation'
                    : 'Web Speech API not supported in this browser'
                }
                className={`px-2 py-1 rounded-md font-medium transition-colors ${
                  voice.sttMode === 'browser'
                    ? 'bg-focus text-white'
                    : 'text-ink-muted hover:text-ink disabled:opacity-40'
                }`}
              >
                Live Mic
              </button>
              <button
                type="button"
                onClick={() => voice.setSttMode('cloud')}
                disabled={!voice.cloudSttSupported}
                title={
                  voice.cloudSttSupported
                    ? 'Precision Gemini Multimodal Audio Speech-to-Text'
                    : 'Configure Gemini/OpenAI key in Settings for cloud transcription'
                }
                className={`px-2 py-1 rounded-md font-medium transition-colors ${
                  voice.sttMode === 'cloud'
                    ? 'bg-focus text-white'
                    : 'text-ink-muted hover:text-ink disabled:opacity-40'
                }`}
              >
                Gemini Audio
              </button>
            </div>

            {/* Hands-free Auto-Send Toggle */}
            <button
              type="button"
              onClick={() => voice.setAutoSendVoice(!voice.autoSendVoice)}
              title="Automatically send question when voice dictation finishes"
              className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold flex items-center gap-1 transition-colors ${
                voice.autoSendVoice
                  ? 'border-focus bg-focus/10 text-focus'
                  : 'border-border bg-canvas text-ink-muted hover:text-ink'
              }`}
            >
              <Radio size={12} />
              <span>Auto-Send</span>
            </button>

            {/* Auto-Speak Toggle */}
            {voice.ttsSupported && (
              <button
                type="button"
                onClick={() => {
                  const next = !voice.autoSpeak;
                  voice.setAutoSpeak(next);
                  if (!next) voice.stopSpeaking();
                }}
                title="Automatically read tutor responses aloud"
                className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold flex items-center gap-1 transition-colors ${
                  voice.autoSpeak
                    ? 'border-good-leaf bg-good-leaf/10 text-good-leaf'
                    : 'border-border bg-canvas text-ink-muted hover:text-ink'
                }`}
              >
                {voice.autoSpeak ? <Volume2 size={12} /> : <VolumeX size={12} />}
                <span>Auto-Speak</span>
              </button>
            )}

            {/* Playback Speed */}
            {voice.ttsSupported && (
              <select
                aria-label="Speech Speed"
                value={voice.speechRate}
                onChange={(e) => voice.setSpeechRate(Number(e.target.value))}
                className="text-[11px] rounded-md bg-canvas border border-border px-1.5 py-1 text-ink font-mono focus:outline-none"
              >
                <option value={0.85}>0.85x</option>
                <option value={1}>1.0x</option>
                <option value={1.15}>1.15x</option>
                <option value={1.35}>1.35x</option>
              </select>
            )}

            {/* Active Stop Speaking pill */}
            {voice.isSpeaking && (
              <button
                type="button"
                onClick={voice.stopSpeaking}
                className="px-2.5 py-1 rounded-lg bg-weak-rose/15 border border-weak-rose/30 text-weak-rose text-[11px] font-semibold flex items-center gap-1 animate-pulse"
              >
                <Square size={11} />
                <span>Stop Audio</span>
              </button>
            )}
          </div>
        </div>

        {/* Messages Area: Futuristic Aura Centerpiece when empty, Glass Dock when active */}
        {isEmptyChat ? (
          <div className="relative flex-1 overflow-y-auto flex flex-col items-center justify-center px-4 md:px-6 py-8 tutor-aura">
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              className="relative z-10 w-full max-w-reading mx-auto flex flex-col items-center space-y-6"
            >
              <div className="text-center space-y-3">
                <div className="h-12 w-12 rounded-2xl bg-gradient-to-br from-focus to-indigo-500 text-white flex items-center justify-center mx-auto shadow-[0_8px_28px_-6px_rgba(20,184,166,0.45)] ring-1 ring-white/20">
                  <Sparkles size={22} />
                </div>
                <h3 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
                  Ask your AI Academic Tutor
                </h3>
                <p className="text-xs md:text-sm text-ink-muted max-w-md mx-auto">
                  Ask conceptual questions, attach multiple images or PDFs, or request exam answers grounded in your study material.
                </p>
              </div>

              {/* Prominently centered glass prompt composer */}
              {composerContent}

              <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                {[
                  'Explain PN junction diode for 5 marks',
                  'How does Quicksort compare to Mergesort?',
                  'Explain BCNF vs 3NF with an example',
                ].map((preset, idx) => (
                  <button
                    key={idx}
                    onClick={() => setInputQuestion(preset)}
                    className="px-3.5 py-1.5 rounded-full glass-surface border border-border hover:border-focus/50 hover:text-ink text-xs text-ink-muted transition-colors shadow-sm"
                  >
                    {preset}
                  </button>
                ))}
              </div>
            </motion.div>
          </div>
        ) : (
          <>
            <div className="flex-1 overflow-y-auto p-4 md:p-6">
              <div className="max-w-reading mx-auto space-y-6">

            {pendingTopicContext && (
              <div className="w-full max-w-reading mx-auto px-4 py-2.5 rounded-xl bg-focus/10 border border-focus/30 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <Sparkles size={14} className="text-focus flex-shrink-0" />
                  <span className="text-ink truncate">
                    Focused remediation topic ready: <strong>{pendingTopicContext}</strong> — review and press Send.
                  </span>
                </div>
                <div className="flex items-center gap-2 flex-shrink-0">
                  {onStartFocusedPractice && (
                    <button
                      type="button"
                      onClick={() => onStartFocusedPractice(pendingTopicContext)}
                      className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1 transition-colors"
                    >
                      <Award size={12} className="text-focus" />
                      <span>Practice Quiz</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setPendingTopicContext(null)}
                    className="text-ink-muted hover:text-ink text-[11px] font-medium"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            )}

            {messages.map((m, msgIndex) => {
              const isUser = m.role === 'user';
              return (
                <motion.div
                  key={m.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                  className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                >
                  {isUser ? (
                    /* Student Question Bubble + Attached Images/Documents */
                    <div className="max-w-[85%] flex flex-col items-end">
                      {m.attachments && m.attachments.length > 0 && (
                        <MessageAttachmentsGrid
                          attachments={m.attachments}
                          onPreviewImage={(url, title) => setLightboxImage({ url, title })}
                        />
                      )}
                      <div className="rounded-2xl rounded-tr-sm bg-focus/10 text-ink border border-focus/20 px-4 py-3 text-sm leading-relaxed shadow-sm">
                        {m.content}
                      </div>
                    </div>
                  ) : (
                    /* AI Assistant Response — Full-width Prose per §7A */
                    <div className="w-full space-y-3 pt-2">
                      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1.5 text-xs text-ink-muted font-medium pb-1.5 border-b border-border/40">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="font-heading font-semibold text-focus whitespace-nowrap">AI Tutor</span>
                          <span>·</span>
                          <span className="font-mono text-[11px] truncate">{m.agent_name || 'Gemini 2.0 Flash'}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                          {voice.ttsSupported && m.content && (
                            <button
                              type="button"
                              onClick={() => voice.speakMessage(String(m.id), m.content)}
                              className={`text-xs flex items-center gap-1 font-semibold transition-colors ${
                                voice.speakingMessageId === String(m.id) && voice.isSpeaking
                                  ? 'text-weak-rose'
                                  : 'text-ink-muted hover:text-focus'
                              }`}
                              title="Listen to response aloud"
                            >
                              {voice.speakingMessageId === String(m.id) && voice.isSpeaking ? (
                                <>
                                  <Square size={12} />
                                  <span>Stop</span>
                                </>
                              ) : (
                                <>
                                  <Volume2 size={13} />
                                  <span>Listen</span>
                                </>
                              )}
                            </button>
                          )}
                          {m.content && (
                            <button
                              type="button"
                              onClick={() => void handleCopyMessage(String(m.id), m.content)}
                              className="text-xs flex items-center gap-1 font-semibold text-ink-muted hover:text-focus transition-colors"
                              title="Copy response"
                            >
                              {copiedMsgId === String(m.id) ? (
                                <>
                                  <Check size={12} className="text-good" />
                                  <span className="text-good">Copied</span>
                                </>
                              ) : (
                                <>
                                  <Copy size={12} />
                                  <span>Copy</span>
                                </>
                              )}
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={isStreaming || regeneratingMsgId !== null}
                            onClick={() => handleRegenerateResponse(msgIndex, m.id)}
                            className="text-xs flex items-center gap-1 font-semibold text-ink-muted hover:text-focus transition-colors disabled:opacity-40"
                            title="Regenerate response using this conversation"
                          >
                            <RotateCcw
                              size={12}
                              className={regeneratingMsgId === m.id ? 'animate-spin' : ''}
                            />
                            <span>Regenerate</span>
                          </button>
                          {m.citations && m.citations.length > 0 && (
                            <button
                              onClick={() => setSelectedCitations(m.citations || [])}
                              className="text-xs text-focus hover:underline flex items-center gap-1 font-semibold"
                            >
                              <BookOpen size={13} />
                              <span>{m.citations.length} Grounded Sources</span>
                            </button>
                          )}
                        </div>
                      </div>

                      {/* Interactive Agent 3.0 Lifecycle, Tool Trace & Approval Card */}
                      {(m.agent_run_id || m.approval_id || m.approval_preview || (m.tool_calls && m.tool_calls.length > 0)) && (
                        <AgentApprovalCard
                          runId={m.agent_run_id}
                          lifecycleState={m.lifecycle_state}
                          approvalId={m.approval_id}
                          approvalRequired={m.approval_required}
                          approvalSummary={m.approval_summary}
                          affectedUtilities={m.affected_utilities}
                          preview={m.approval_preview}
                          verification={m.verification}
                          toolCalls={m.tool_calls}
                          timeline={m.timeline}
                          onNavigate={onNavigate}
                        />
                      )}

                      {/* Main Markdown Content (GFM tables, KaTeX math, syntax-highlighted code, safe) */}
                      <MarkdownContent content={m.content} />

                      {/* Clickable Web Citation Chips (shown when web research sources are attached) */}
                      {(() => {
                        const webRefs = (m.citations || []).filter((c) => isSafeHttpUrl(c.url));
                        if (webRefs.length === 0) return null;
                        return (
                          <div className="flex flex-wrap items-center gap-1.5 pt-1">
                            <span className="text-[11px] font-mono uppercase tracking-wider text-ink-muted mr-1 flex items-center gap-1">
                              <Globe size={11} className="text-focus" />
                              Web Sources:
                            </span>
                            {webRefs.map((c, cIdx) => (
                              <a
                                key={`${c.url}-${cIdx}`}
                                href={c.url!.trim()}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-focus/25 bg-focus/8 hover:bg-focus/15 text-[11px] font-medium text-focus transition-colors max-w-[260px]"
                                title={getSourceDisplayTitle(c)}
                              >
                                <span className="truncate">
                                  {c.domain || getSourceDisplayTitle(c)}
                                </span>
                                <ExternalLink size={10} className="flex-shrink-0" />
                              </a>
                            ))}
                          </div>
                        );
                      })()}
                    </div>
                  )}
                </motion.div>
              );
            })}

            {/* Live Streaming Response Block */}
            {isStreaming && (
              <div className="w-full space-y-3 pt-2">
                <div className="flex items-center justify-between gap-2 text-xs text-ink-muted font-medium pb-1 border-b border-border/40">
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-focus animate-pulse" />
                    <span className="font-heading font-semibold text-focus">AI Tutor Streaming</span>
                    {streamStage && (
                      <span className="text-[11px] text-ink-muted italic">· {streamStage}</span>
                    )}
                  </div>
                  {streamSources.length > 0 && (
                    <span className="text-[11px] font-mono text-focus flex items-center gap-1">
                      <Globe size={11} />
                      <span>{streamSources.length} sources retrieved</span>
                    </span>
                  )}
                </div>

                {liveAgentEvents.length > 0 && (
                  <div className="rounded-xl border border-focus/20 bg-surface/70 px-3 py-2 flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                    {liveAgentEvents.slice(-6).map((ev, i) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 rounded-md bg-focus/10 border border-focus/20 text-focus"
                      >
                        {ev.tool ? `${ev.type.replace(/_/g, ' ')}: ${ev.tool}` : ev.state || ev.type}
                      </span>
                    ))}
                  </div>
                )}

                {streamProviderNotice && (
                  <div className="p-2.5 rounded-lg bg-spark/10 border border-spark/30 text-xs text-spark flex items-center gap-2">
                    <AlertCircle size={15} className="flex-shrink-0" />
                    <span>{streamProviderNotice}</span>
                  </div>
                )}

                {streamTokens ? (
                  <MarkdownContent content={streamTokens} />
                ) : (
                  <div className="text-sm text-ink-muted italic">
                    Synthesizing response from retrieved materials...
                  </div>
                )}
              </div>
            )}

                <div ref={messagesEndRef} />
              </div>
            </div>

            {/* 3. Docked Glass Bottom Composer (always visible above mobile fold) */}
            <div className="flex-shrink-0 border-t glass-surface-strong px-3 md:px-4 pt-3 pb-4 md:pb-5 shadow-[0_-6px_24px_rgba(0,0,0,0.08)]">
              {composerContent}
            </div>
          </>
        )}
      </div>

      {/* 4. Slide-out Sources Drawer (when citation chip clicked) */}
      {selectedCitations && (
        <div className="fixed inset-y-0 right-0 w-80 md:w-96 bg-surface border-l border-border shadow-2xl z-50 p-6 flex flex-col">
          <div className="flex items-center justify-between pb-4 border-b border-border">
            <div className="flex items-center gap-2">
              <BookOpen size={18} className="text-focus" />
              <h3 className="font-heading font-bold text-base text-ink">Grounded Sources</h3>
            </div>
            <button
              onClick={() => setSelectedCitations(null)}
              className="p-1 rounded text-ink-muted hover:text-ink"
            >
              ✕
            </button>
          </div>

          <div className="flex-1 overflow-y-auto py-4 space-y-4">
            {selectedCitations.map((c, i) => {
              const hasUrl = isSafeHttpUrl(c.url);
              const label = getSourceDisplayTitle(c);
              return (
                <div key={i} className="p-3.5 rounded-xl bg-canvas border border-border space-y-2">
                  <div className="flex items-start justify-between gap-2 text-xs">
                    {hasUrl ? (
                      <a
                        href={c.url!.trim()}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-semibold text-focus hover:underline flex items-center gap-1.5 min-w-0"
                      >
                        <Globe size={13} className="flex-shrink-0" />
                        <span className="line-clamp-2">{label}</span>
                      </a>
                    ) : (
                      <span className="font-semibold text-ink truncate max-w-[180px]">
                        {label}
                      </span>
                    )}
                    {hasUrl ? (
                      <span className="px-1.5 py-0.5 rounded bg-focus/10 text-focus border border-focus/20 font-mono text-[10px] uppercase flex-shrink-0">
                        Web
                      </span>
                    ) : (
                      <span className="font-mono text-focus font-bold flex-shrink-0">
                        Page {c.page_number ?? 1}
                      </span>
                    )}
                  </div>
                  {hasUrl && c.domain && (
                    <p className="text-[11px] font-mono text-ink-muted truncate">{c.domain}</p>
                  )}
                  <blockquote className="text-xs text-ink-muted italic border-l-2 border-focus/40 pl-2 leading-relaxed">
                    "{c.excerpt}"
                  </blockquote>
                  {hasUrl && (
                    <a
                      href={c.url!.trim()}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-focus hover:underline"
                    >
                      <span>Open Source</span>
                      <ExternalLink size={11} />
                    </a>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
      {/* 5. Accessible Radix UI Mobile Conversation History Drawer (< lg) */}
      <Dialog.Root open={mobileHistoryOpen} onOpenChange={setMobileHistoryOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm lg:hidden" />
          <Dialog.Content className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] glass-surface-strong border-r border-border flex flex-col p-3.5 shadow-2xl lg:hidden focus:outline-none space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-border/80">
              <Dialog.Title className="font-heading font-bold text-sm text-ink flex items-center gap-2">
                <MessageSquare size={15} className="text-focus" />
                <span>Chat History</span>
              </Dialog.Title>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Close chat history"
                  className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted transition-colors"
                >
                  <X size={16} />
                </button>
              </Dialog.Close>
            </div>

            <button
              type="button"
              onClick={() => {
                setMobileHistoryOpen(false);
                void createNewChat();
              }}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-focus hover:bg-focus-hover text-white font-semibold text-xs shadow-sm transition-all"
            >
              <Plus size={15} />
              <span>New Study Chat</span>
            </button>

            <div className="text-[10px] font-mono font-semibold tracking-[0.12em] text-ink-muted/70 uppercase px-1">
              Recent Discussions
            </div>

            <div className="flex-1 overflow-y-auto space-y-1">
              {conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => {
                    void selectConversation(c.id);
                    setMobileHistoryOpen(false);
                  }}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      void selectConversation(c.id);
                      setMobileHistoryOpen(false);
                    }
                  }}
                  className={`group flex items-center justify-between p-2.5 rounded-lg text-xs cursor-pointer transition-colors ${
                    activeConvId === c.id
                      ? 'bg-focus/15 text-focus font-semibold'
                      : 'text-ink-muted hover:bg-surface-muted hover:text-ink'
                  }`}
                >
                  <div className="flex items-center gap-2 overflow-hidden">
                    <FileText size={14} className="flex-shrink-0" />
                    <span className="truncate">{c.title || 'Conversation'}</span>
                  </div>
                  <button
                    type="button"
                    aria-label={`Delete ${c.title || 'conversation'}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      void deleteCurrentChat(c.id);
                    }}
                    className="p-1 rounded text-ink-muted hover:text-weak transition-colors"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
              {conversations.length === 0 && (
                <p className="text-xs text-ink-muted text-center py-6">No saved chats yet.</p>
              )}
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {/* 6. Full-size Image Lightbox Preview */}
      <ImageLightboxModal image={lightboxImage} onClose={() => setLightboxImage(null)} />
    </div>
  );
};
