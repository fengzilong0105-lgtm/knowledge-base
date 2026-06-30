import { Image, Spin, Typography, message } from "antd";
import { useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { fetchMediaBlob, mediaApiPath, openAuthenticatedMedia } from "../api/client";
import { resolveApiBase } from "../api/base";
import { useAuth } from "../auth/AuthContext";

export function getMediaUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  return `${resolveApiBase()}${mediaApiPath(path)}`;
}

export function useDirectMediaAccess(): boolean {
  const { user } = useAuth();
  return !user?.auth_enabled || user.auth_bypass;
}

function useAuthenticatedMediaUrl(storagePath: string | null, directAccess: boolean) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!storagePath || directAccess) {
      setObjectUrl(null);
      setError(null);
      setLoading(false);
      return;
    }

    let revokedUrl: string | null = null;
    let cancelled = false;
    const controller = new AbortController();

    setLoading(true);
    setError(null);

    void fetchMediaBlob(storagePath, controller.signal)
      .then((blob) => {
        if (cancelled) return;
        revokedUrl = URL.createObjectURL(blob);
        setObjectUrl(revokedUrl);
      })
      .catch((err) => {
        if (cancelled || (err instanceof DOMException && err.name === "AbortError")) return;
        setError(err instanceof Error ? err.message : "图片加载失败");
        setObjectUrl(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      controller.abort();
      if (revokedUrl) URL.revokeObjectURL(revokedUrl);
    };
  }, [storagePath, directAccess]);

  return { objectUrl, loading, error };
}

export function isImageHit(metadata: Record<string, unknown>, sourceType?: string): boolean {
  if (sourceType === "image") return true;
  const modality = String(metadata.modality || "");
  return modality === "ocr" || modality === "image_desc";
}

export function getImagePath(
  filePath: string | null | undefined,
  metadata: Record<string, unknown>,
): string | null {
  const imagePath = metadata.image_path;
  if (typeof imagePath === "string" && imagePath) {
    return imagePath;
  }
  return filePath || null;
}

interface ImagePreviewProps {
  filePath?: string | null;
  metadata?: Record<string, unknown>;
  sourceType?: string;
  alt?: string;
  maxHeight?: number;
}

export default function ImagePreview({
  filePath,
  metadata = {},
  sourceType,
  alt = "知识库图片",
  maxHeight = 240,
}: ImagePreviewProps) {
  const directAccess = useDirectMediaAccess();
  const imagePath = getImagePath(filePath, metadata);
  const directUrl = directAccess ? getMediaUrl(imagePath) : null;
  const { objectUrl, loading, error } = useAuthenticatedMediaUrl(imagePath, directAccess);

  if (!imagePath || !isImageHit(metadata, sourceType)) {
    return null;
  }

  if (!directAccess && loading) {
    return <Spin size="small" />;
  }

  if (!directAccess && error) {
    return (
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        预览不可用
      </Typography.Text>
    );
  }

  const src = directUrl ?? objectUrl;
  if (!src) return null;

  return (
    <Image
      src={src}
      alt={alt}
      style={{ maxHeight, borderRadius: 8, border: "1px solid rgba(34, 211, 238, 0.2)" }}
    />
  );
}

interface AuthenticatedMediaLinkProps {
  path: string | null | undefined;
  children: ReactNode;
}

export function AuthenticatedMediaLink({ path, children }: AuthenticatedMediaLinkProps) {
  const directAccess = useDirectMediaAccess();
  const [opening, setOpening] = useState(false);

  if (!path) {
    return <>-</>;
  }

  const handleClick = async (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    if (opening) return;

    if (directAccess) {
      const url = getMediaUrl(path);
      if (url) window.open(url, "_blank", "noopener,noreferrer");
      return;
    }

    setOpening(true);
    try {
      await openAuthenticatedMedia(path);
    } catch (err) {
      message.error(err instanceof Error ? err.message : "无法打开图片");
    } finally {
      setOpening(false);
    }
  };

  return (
    <a href={getMediaUrl(path) ?? "#"} onClick={(event) => void handleClick(event)} rel="noreferrer">
      {opening ? "打开中…" : children}
    </a>
  );
}
