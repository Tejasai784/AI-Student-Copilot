import { getApiBase, getAuthHeaders } from './api';
import { CitationItem } from '../types';

export interface StreamDoneInfo {
  conversationId: number;
  messageId: number;
  modelUsed: string;
  agentV3?: boolean;
  runId?: number;
  lifecycleState?: string;
  approvalRequired?: boolean;
  approvalId?: number;
  affectedUtilities?: string[];
  approvalPreview?: any;
  verification?: Record<string, any>;
  toolCalls?: any[];
}

export interface StreamCallbacks {
  onStatus?: (stage: string, message: string, provider?: string, model?: string) => void;
  onToken?: (text: string) => void;
  onSources?: (sources: CitationItem[]) => void;
  onAgentStep?: (step: { agent: string; action: string }) => void;
  onAgentEvent?: (eventType: string, data: any) => void;
  onProviderSwitch?: (fromProvider: string, toProvider: string, reason: string) => void;
  onDone?: (info: StreamDoneInfo) => void;
  onError?: (err: Error) => void;
}

const API_BASE = getApiBase();

export function streamChat(
  params: {
    question: string;
    subjectId?: number;
    style?: string;
    conversationId?: number;
    attachmentIds?: string[];
    agentMode?: boolean;
    autoApprove?: boolean;
  },
  callbacks: StreamCallbacks,
  abortSignal?: AbortSignal
): Promise<void> {
  return new Promise(async (resolve, reject) => {
    try {
      const response = await fetch(`${API_BASE}/chat/stream`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'text/event-stream',
          ...getAuthHeaders(),
        },
        body: JSON.stringify({
          question: params.question,
          subject_id: params.subjectId,
          style: params.style || 'Simple explanation',
          conversation_id: params.conversationId,
          attachment_ids: params.attachmentIds || [],
          ...(params.agentMode !== undefined ? { agent_mode: params.agentMode } : {}),
          ...(params.autoApprove !== undefined ? { auto_approve: params.autoApprove } : {}),
        }),
        signal: abortSignal,
      });

      if (!response.ok) {
        throw new Error(`Streaming failed with status: ${response.status} ${response.statusText}`);
      }

      if (!response.body) {
        throw new Error('ReadableStream not supported by browser.');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || ''; // retain incomplete last line

        let currentEvent = 'message';
        let currentData = '';

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed) {
            // End of an SSE event chunk
            if (currentData) {
              try {
                const parsed = JSON.parse(currentData);
                handleEvent(currentEvent, parsed, callbacks);
              } catch {
                // non-json payload or keepalive
              }
            }
            currentEvent = 'message';
            currentData = '';
            continue;
          }

          if (trimmed.startsWith('event:')) {
            currentEvent = trimmed.replace('event:', '').trim();
          } else if (trimmed.startsWith('data:')) {
            currentData += trimmed.replace('data:', '').trim();
          }
        }
      }

      resolve();
    } catch (err: any) {
      if (err.name === 'AbortError') {
        resolve();
      } else {
        callbacks.onError?.(err);
        reject(err);
      }
    }
  });
}

function handleEvent(event: string, data: any, callbacks: StreamCallbacks) {
  switch (event) {
    case 'status':
      callbacks.onStatus?.(data.stage, data.message || '', data.provider, data.model);
      break;
    case 'token':
      if (data.text) {
        callbacks.onToken?.(data.text);
      }
      break;
    case 'source':
      if (data.sources) {
        callbacks.onSources?.(data.sources);
      }
      break;
    case 'agent_step':
      callbacks.onAgentStep?.(data);
      break;
    case 'agent_status':
    case 'context_retrieved':
    case 'planning_started':
    case 'plan_generated':
    case 'tool_call_started':
    case 'tool_call_completed':
    case 'approval_required':
    case 'execution_started':
    case 'execution_completed':
    case 'execution_failed':
    case 'verification_completed':
    case 'agent_finished':
      callbacks.onAgentEvent?.(event, data);
      break;
    case 'provider_switch':
      callbacks.onProviderSwitch?.(
        data.from_provider || 'Gemini',
        data.to_provider || 'Offline',
        data.reason || 'Fallback'
      );
      break;
    case 'done':
      callbacks.onDone?.({
        conversationId: data.conversation_id,
        messageId: data.message_id,
        modelUsed: data.model_used,
        agentV3: Boolean(data.agent_v3),
        runId: data.run_id,
        lifecycleState: data.lifecycle_state,
        approvalRequired: Boolean(data.approval_required),
        approvalId: data.approval_id,
        affectedUtilities: data.affected_utilities,
        approvalPreview: data.approval_preview,
        verification: data.verification,
        toolCalls: data.tool_calls,
      });
      break;
    case 'error':
      callbacks.onError?.(new Error(data.message || 'Stream error occurred.'));
      break;
  }
}
