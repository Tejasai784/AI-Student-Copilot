import React, { useEffect, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { motion } from 'framer-motion';
import {
  FileText,
  Image as ImageIcon,
  Loader2,
  X,
  AlertCircle,
  Download,
  Maximize2,
} from 'lucide-react';
import { api } from '../../lib/api';
import { ChatAttachmentItem } from '../../types';

export interface StagedAttachment {
  localId: string;
  file: File;
  kind: 'image' | 'document';
  localPreviewUrl?: string;
  uploading: boolean;
  error?: string;
  uploaded?: ChatAttachmentItem;
}

export function formatFileSize(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const AuthAttachmentImage: React.FC<{
  previewUrl: string;
  alt: string;
  className?: string;
  onResolvedUrl?: (url: string) => void;
}> = ({ previewUrl, alt, className = '', onResolvedUrl }) => {
  const [src, setSrc] = useState<string | null>(
    previewUrl.startsWith('blob:') ? previewUrl : null
  );
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;

    if (!previewUrl) {
      setFailed(true);
      return;
    }

    if (previewUrl.startsWith('blob:')) {
      setSrc(previewUrl);
      setFailed(false);
      onResolvedUrl?.(previewUrl);
      return;
    }

    setFailed(false);
    api
      .fetchChatAttachmentBlobUrl(previewUrl)
      .then((blobUrl) => {
        objectUrl = blobUrl;
        if (active) {
          setSrc(blobUrl);
          onResolvedUrl?.(blobUrl);
        } else {
          URL.revokeObjectURL(blobUrl);
        }
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [previewUrl]);

  if (failed) {
    return (
      <div className={`flex items-center justify-center bg-surface-muted text-ink-muted ${className}`}>
        <ImageIcon size={16} />
      </div>
    );
  }

  if (!src) {
    return (
      <div className={`flex items-center justify-center bg-surface-muted text-ink-muted ${className}`}>
        <Loader2 size={14} className="animate-spin" />
      </div>
    );
  }

  return <img src={src} alt={alt} className={className} />;
};

export const StagedAttachmentsBar: React.FC<{
  items: StagedAttachment[];
  onRemove: (localId: string) => void;
  onPreviewImage: (url: string, title: string) => void;
}> = ({ items, onRemove, onPreviewImage }) => {
  if (items.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 px-1 pb-1" aria-label="Staged attachments">
      {items.map((item) => {
        const displayName = item.uploaded?.filename || item.file.name;
        const sizeLabel = formatFileSize(item.uploaded?.size_bytes || item.file.size);
        const pages = item.uploaded?.total_pages || 0;
        const isImage = item.kind === 'image';

        if (isImage && item.localPreviewUrl) {
          return (
            <div
              key={item.localId}
              className={`relative group rounded-xl border overflow-hidden flex items-center gap-2 pr-2.5 bg-canvas transition-colors ${
                item.error ? 'border-weak-rose/50 bg-weak-rose/5' : 'border-border'
              }`}
            >
              <button
                type="button"
                onClick={() => onPreviewImage(item.localPreviewUrl!, displayName)}
                className="relative h-12 w-12 flex-shrink-0 overflow-hidden bg-surface-muted"
                title="Preview image"
              >
                <img
                  src={item.localPreviewUrl}
                  alt={displayName}
                  className="h-full w-full object-cover"
                />
                {item.uploading && (
                  <div className="absolute inset-0 bg-canvas/70 flex items-center justify-center">
                    <Loader2 size={14} className="animate-spin text-focus" />
                  </div>
                )}
              </button>

              <div className="min-w-0 max-w-[140px]">
                <p className="text-[11px] font-medium text-ink truncate">{displayName}</p>
                {item.error ? (
                  <p className="text-[10px] text-weak-rose truncate flex items-center gap-0.5">
                    <AlertCircle size={10} />
                    <span>{item.error}</span>
                  </p>
                ) : (
                  <p className="text-[10px] text-ink-muted">
                    {item.uploading ? 'Uploading...' : `Image · ${sizeLabel}`}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={() => onRemove(item.localId)}
                className="p-0.5 rounded-full bg-surface-muted hover:bg-weak-rose hover:text-white text-ink-muted transition-colors"
                title="Remove attachment"
                aria-label={`Remove ${displayName}`}
              >
                <X size={12} />
              </button>
            </div>
          );
        }

        return (
          <div
            key={item.localId}
            className={`rounded-xl border px-2.5 py-1.5 flex items-center gap-2 bg-canvas transition-colors ${
              item.error ? 'border-weak-rose/50 bg-weak-rose/5' : 'border-border'
            }`}
          >
            <div className="h-8 w-8 rounded-lg bg-focus/10 text-focus flex items-center justify-center flex-shrink-0">
              {item.uploading ? (
                <Loader2 size={14} className="animate-spin" />
              ) : item.error ? (
                <AlertCircle size={14} className="text-weak-rose" />
              ) : (
                <FileText size={14} />
              )}
            </div>

            <div className="min-w-0 max-w-[175px]">
              <p className="text-[11px] font-medium text-ink truncate">{displayName}</p>
              {item.error ? (
                <p className="text-[10px] text-weak-rose truncate">{item.error}</p>
              ) : (
                <p className="text-[10px] text-ink-muted truncate">
                  {item.uploading
                    ? 'Reading document...'
                    : item.uploaded?.is_scanned_pdf
                    ? `Scanned PDF · ${sizeLabel}`
                    : pages > 0
                    ? `${pages} ${pages === 1 ? 'page' : 'pages'} · ${sizeLabel}`
                    : sizeLabel}
                </p>
              )}
            </div>

            <button
              type="button"
              onClick={() => onRemove(item.localId)}
              className="p-0.5 rounded-full bg-surface-muted hover:bg-weak-rose hover:text-white text-ink-muted transition-colors"
              title="Remove attachment"
              aria-label={`Remove ${displayName}`}
            >
              <X size={12} />
            </button>
          </div>
        );
      })}
    </div>
  );
};

export const MessageAttachmentsGrid: React.FC<{
  attachments: ChatAttachmentItem[];
  onPreviewImage: (url: string, title: string) => void;
}> = ({ attachments, onPreviewImage }) => {
  const [resolvedUrls, setResolvedUrls] = useState<Record<string, string>>({});

  if (!attachments || attachments.length === 0) return null;

  const handleDownload = async (att: ChatAttachmentItem) => {
    try {
      const blobUrl = await api.fetchChatAttachmentBlobUrl(att.preview_url);
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = att.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
    } catch {
      // ignore failed download
    }
  };

  return (
    <div className="flex flex-wrap gap-2 mb-2 justify-end">
      {attachments.map((att) => {
        if (att.kind === 'image') {
          const activeUrl = resolvedUrls[att.id] || att.preview_url;
          return (
            <button
              key={att.id}
              type="button"
              onClick={() => {
                if (activeUrl.startsWith('blob:') || activeUrl.startsWith('http')) {
                  onPreviewImage(activeUrl, att.filename);
                } else {
                  api.fetchChatAttachmentBlobUrl(att.preview_url)
                    .then((url) => onPreviewImage(url, att.filename))
                    .catch(() => {});
                }
              }}
              className="group relative rounded-xl overflow-hidden border border-focus/25 bg-surface shadow-sm max-w-[200px]"
              title={`View ${att.filename}`}
            >
              <AuthAttachmentImage
                previewUrl={att.preview_url}
                alt={att.filename}
                className="h-28 w-auto max-w-[200px] object-cover"
                onResolvedUrl={(url) =>
                  setResolvedUrls((prev) => (prev[att.id] === url ? prev : { ...prev, [att.id]: url }))
                }
              />
              <div className="absolute inset-0 bg-black/0 group-hover:bg-black/30 transition-colors flex items-center justify-center">
                <Maximize2 size={16} className="text-white opacity-0 group-hover:opacity-100 transition-opacity" />
              </div>
              <div className="px-2 py-1 text-[10px] text-ink-muted bg-surface/95 truncate text-left">
                {att.filename}
              </div>
            </button>
          );
        }

        return (
          <button
            key={att.id}
            type="button"
            onClick={() => handleDownload(att)}
            className="flex items-center gap-2 px-2.5 py-1.5 rounded-xl bg-surface border border-focus/25 hover:border-focus/50 text-left transition-colors max-w-[220px]"
            title={`Download ${att.filename}`}
          >
            <div className="h-7 w-7 rounded-lg bg-focus/10 text-focus flex items-center justify-center flex-shrink-0">
              <FileText size={14} />
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-[11px] font-semibold text-ink truncate">{att.filename}</p>
              <p className="text-[10px] text-ink-muted">
                {att.is_scanned_pdf
                  ? 'Scanned PDF'
                  : att.total_pages
                  ? `${att.total_pages} ${att.total_pages === 1 ? 'page' : 'pages'} · ${formatFileSize(att.size_bytes)}`
                  : formatFileSize(att.size_bytes)}
              </p>
            </div>
            <Download size={12} className="text-ink-muted flex-shrink-0" />
          </button>
        );
      })}
    </div>
  );
};

export const ImageLightboxModal: React.FC<{
  image: { url: string; title: string } | null;
  onClose: () => void;
}> = ({ image, onClose }) => {
  return (
    <Dialog.Root open={Boolean(image)} onOpenChange={(open) => { if (!open) onClose(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm" />
        <Dialog.Content className="fixed inset-0 z-50 flex items-center justify-center p-4 pointer-events-none focus:outline-none">
          {image && (
            <motion.div
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
              className="pointer-events-auto relative max-w-4xl max-h-[90vh] glass-surface-strong border border-border rounded-2xl overflow-hidden shadow-2xl flex flex-col"
            >
              <div className="flex items-center justify-between px-4 py-2.5 border-b border-border/80">
                <Dialog.Title className="text-xs font-semibold text-ink truncate max-w-md">
                  {image.title}
                </Dialog.Title>
                <Dialog.Close asChild>
                  <button
                    type="button"
                    className="p-1 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted transition-colors"
                    aria-label="Close preview"
                  >
                    <X size={16} />
                  </button>
                </Dialog.Close>
              </div>
              <div className="p-3 overflow-auto flex items-center justify-center bg-canvas/80">
                <img
                  src={image.url}
                  alt={image.title}
                  className="max-h-[75vh] max-w-full rounded-lg object-contain"
                />
              </div>
            </motion.div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
};
