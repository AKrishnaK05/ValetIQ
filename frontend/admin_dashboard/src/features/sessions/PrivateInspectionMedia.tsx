import React, { useEffect, useState } from 'react';
import { api } from '../../api';
import { Button, Skeleton, Surface } from '../../design-system';

interface PrivateInspectionMediaProps {
  token: string;
  photoUrls: string[];
}

interface MediaEntry {
  url: string;
  blobUrl: string | null;
  loading: boolean;
  error: string | null;
}

/**
 * Fetches private inspection photographs using Bearer authorization,
 * renders via temporary object URLs, and revokes all URLs on cleanup.
 */
export const PrivateInspectionMedia: React.FC<PrivateInspectionMediaProps> = ({ token, photoUrls }) => {
  const [entries, setEntries] = useState<MediaEntry[]>([]);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    if (!token || photoUrls.length === 0) {
      setEntries([]);
      return;
    }

    let cancelled = false;
    const createdUrls: string[] = [];

    setEntries(photoUrls.map((url) => ({ url, blobUrl: null, loading: true, error: null })));

    void Promise.all(
      photoUrls.map(async (url, idx) => {
        try {
          const blobUrl = await api.fetchPrivateMediaBlobUrl(token, url);
          if (cancelled) {
            URL.revokeObjectURL(blobUrl);
            return;
          }
          createdUrls.push(blobUrl);
          setEntries((prev) =>
            prev.map((item, i) => (i === idx ? { url, blobUrl, loading: false, error: null } : item))
          );
        } catch (err) {
          if (cancelled) return;
          setEntries((prev) =>
            prev.map((item, i) =>
              i === idx
                ? { url, blobUrl: null, loading: false, error: err instanceof Error ? err.message : 'Unable to load photo' }
                : item
            )
          );
        }
      })
    );

    return () => {
      cancelled = true;
      createdUrls.forEach((u) => URL.revokeObjectURL(u));
    };
  }, [token, photoUrls, reloadTick]);

  if (photoUrls.length === 0) return null;

  return (
    <Surface elevated>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <span style={{ fontSize: 11.5, color: 'var(--viq-text-muted)', fontWeight: 600 }}>
          INSPECTION MEDIA ({photoUrls.length})
        </span>
        {entries.some((e) => e.error) && (
          <Button size="sm" variant="ghost" onClick={() => setReloadTick((n) => n + 1)}>
            Retry
          </Button>
        )}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}>
        {entries.map((entry, idx) =>
          entry.loading ? (
            <Skeleton key={entry.url} height={96} />
          ) : entry.blobUrl ? (
            <img
              key={entry.url}
              src={entry.blobUrl}
              alt={`Vehicle inspection photo ${idx + 1}`}
              style={{
                width: '100%',
                height: 96,
                objectFit: 'cover',
                borderRadius: 'var(--viq-radius-md)',
                border: '1px solid var(--viq-border-subtle)',
              }}
            />
          ) : (
            <div
              key={entry.url}
              role="status"
              style={{
                height: 96,
                padding: 8,
                borderRadius: 'var(--viq-radius-md)',
                border: '1px solid var(--viq-border-subtle)',
                fontSize: 11.5,
                color: 'var(--viq-text-muted)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                textAlign: 'center',
              }}
            >
              {entry.error || 'Photo unavailable'}
            </div>
          )
        )}
      </div>
    </Surface>
  );
};
