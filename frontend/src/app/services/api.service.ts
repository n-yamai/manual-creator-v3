import { Injectable } from '@angular/core';
import { HttpClient, HttpEventType } from '@angular/common/http';
import { Observable } from 'rxjs';
import { map } from 'rxjs/operators';

export interface ManualImage {
  id: number;
  manual_id: number;
  image_path: string;
  timestamp: number | null;
  description: string;
  image_type?: string;
  sort_order?: number;
  created_at: string;
}

export interface ManualRevision {
  id: number;
  manual_id: number;
  revision_number?: number;
  title: string;
  content: string | null;
  change_summary: string;
  created_at: string;
}

export interface Manual {
  id: number;
  title: string;
  content: string;
  video_path: string | null;
  category?: string;
  tags?: string;
  status?: 'draft' | 'review' | 'published' | string;
  is_favorite?: boolean;
  template_type?: string;
  created_at: string;
  updated_at: string;
  thumbnail_path?: string | null;
  image_count?: number;
  step_count?: number;
  reading_time_minutes?: number;
  revision_count?: number;
  images?: ManualImage[];
}

export interface DashboardStats {
  total_manuals: number;
  published_count: number;
  draft_count: number;
  review_count: number;
  favorite_count: number;
  with_video_count: number;
  total_images: number;
  categories: { [key: string]: number };
}

export interface AiModel {
  id: string;
  name: string;
  description?: string;
  is_enabled?: boolean;
  sort_order?: number;
  updated_at?: string;
}

export interface ApiKeyItem {
  id: string;
  label: string;
  masked_key: string;
  is_active: boolean;
}

export interface ApiKeysStatus {
  active_id: string | null;
  active_label: string | null;
  keys: ApiKeyItem[];
  using_fallback: boolean;
  fallback_masked_key: string | null;
}

export interface ApiKeyStatus {
  is_set: boolean;
  masked_key: string | null;
  using_fallback: boolean;
}

export interface BackupItem {
  filename: string;
  size_bytes: number;
  created_at: string;
  manual_count: number | null;
  video_count: number | null;
  image_count: number | null;
  source?: string;
}

export interface BackupRestoreResult {
  message: string;
  restored_videos: number;
  restored_images: number;
}

export interface UploadVideoOptions {
  file: File;
  title?: string;
  category?: string;
  tags?: string;
  templateType?: string;
  detailLevel?: string;
  promptInstruction?: string;
  modelName?: string;
  skipAi?: boolean;
}

@Injectable({
  providedIn: 'root'
})
export class ApiService {
  private get baseUrl(): string {
    // v3 バックエンドのホストポート 3004 へ動的に接続する
    const hostname = (typeof window !== 'undefined' && window.location && window.location.hostname)
      ? window.location.hostname
      : 'localhost';
    return `http://${hostname}:3004`;
  }

  private get apiUrl(): string {
    return `${this.baseUrl}/api`;
  }

  private get defaultOptions() {
    return { withCredentials: true };
  }

  constructor(private http: HttpClient) {}

  getModels(): Observable<AiModel[]> {
    return this.http.get<AiModel[]>(`${this.apiUrl}/models`, this.defaultOptions);
  }

  getSettingsModels(): Observable<AiModel[]> {
    return this.http.get<AiModel[]>(`${this.apiUrl}/settings/models`, this.defaultOptions);
  }

  syncSettingsModels(): Observable<AiModel[]> {
    return this.http.post<AiModel[]>(`${this.apiUrl}/settings/models/sync`, {}, this.defaultOptions);
  }

  updateEnabledModels(enabledModelIds: string[]): Observable<AiModel[]> {
    return this.http.put<AiModel[]>(
      `${this.apiUrl}/settings/models`,
      { enabled_model_ids: enabledModelIds },
      this.defaultOptions
    );
  }

  getApiKeysStatus(): Observable<ApiKeysStatus> {
    return this.http.get<ApiKeysStatus>(`${this.apiUrl}/settings/api-keys`, this.defaultOptions);
  }

  addApiKey(label: string, apiKey: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/settings/api-keys`, { label, api_key: apiKey }, this.defaultOptions);
  }

  setActiveApiKey(id: string): Observable<any> {
    return this.http.put(`${this.apiUrl}/settings/api-keys/active`, { id }, this.defaultOptions);
  }

  deleteApiKeyItem(id: string): Observable<any> {
    return this.http.delete(`${this.apiUrl}/settings/api-keys/${id}`, this.defaultOptions);
  }

  getApiKeyStatus(): Observable<ApiKeyStatus> {
    return this.http.get<ApiKeyStatus>(`${this.apiUrl}/settings/api-key`, this.defaultOptions);
  }

  getDashboardStats(): Observable<DashboardStats> {
    return this.http.get<DashboardStats>(`${this.apiUrl}/stats/summary`, this.defaultOptions);
  }

  getManuals(): Observable<Manual[]> {
    return this.http.get<Manual[]>(`${this.apiUrl}/manuals`, this.defaultOptions);
  }

  getManual(id: number): Observable<Manual> {
    return this.http.get<Manual>(`${this.apiUrl}/manuals/${id}`, this.defaultOptions);
  }

  updateManual(id: number, data: {
    title?: string;
    content?: string;
    category?: string;
    tags?: string;
    status?: string;
    is_favorite?: boolean;
    change_summary?: string;
  }): Observable<Manual> {
    return this.http.put<Manual>(`${this.apiUrl}/manuals/${id}`, data, this.defaultOptions);
  }

  toggleFavorite(id: number): Observable<Manual> {
    return this.http.patch<Manual>(`${this.apiUrl}/manuals/${id}/favorite`, {}, this.defaultOptions);
  }

  duplicateManual(id: number): Observable<Manual> {
    return this.http.post<Manual>(`${this.apiUrl}/manuals/${id}/duplicate`, {}, this.defaultOptions);
  }

  deleteManual(id: number): Observable<any> {
    return this.http.delete<any>(`${this.apiUrl}/manuals/${id}`, this.defaultOptions);
  }

  getRevisions(manualId: number): Observable<ManualRevision[]> {
    return this.http.get<ManualRevision[]>(`${this.apiUrl}/manuals/${manualId}/revisions`, this.defaultOptions);
  }

  restoreRevision(manualId: number, revisionId: number): Observable<Manual> {
    return this.http.post<Manual>(`${this.apiUrl}/manuals/${manualId}/revisions/${revisionId}/restore`, {}, this.defaultOptions);
  }

  uploadVideoWithOptions(opts: UploadVideoOptions): Observable<{ status: string; progress?: number; body?: Manual }> {
    const formData = new FormData();
    formData.append('file', opts.file);
    if (opts.title) formData.append('title', opts.title);
    if (opts.category) formData.append('category', opts.category);
    if (opts.tags) formData.append('tags', opts.tags);
    if (opts.templateType) formData.append('template_type', opts.templateType);
    if (opts.detailLevel) formData.append('detail_level', opts.detailLevel);
    if (opts.promptInstruction) formData.append('prompt_instruction', opts.promptInstruction);
    if (opts.modelName) formData.append('model_name', opts.modelName);
    if (opts.skipAi) formData.append('skip_ai', 'true');

    return this.http.post<Manual>(`${this.apiUrl}/manuals/upload`, formData, {
      ...this.defaultOptions,
      reportProgress: true,
      observe: 'events'
    }).pipe(
      map(event => {
        switch (event.type) {
          case HttpEventType.UploadProgress:
            const progress = event.total ? Math.round((100 * event.loaded) / event.total) : 0;
            return { status: 'progress', progress };
          case HttpEventType.Response:
            return { status: 'completed', body: event.body as Manual };
          default:
            return { status: 'pending' };
        }
      })
    );
  }

  generateFromExistingVideo(
    manualId: number,
    options: {
      prompt_instruction?: string;
      model_name?: string;
      template_type?: string;
      detail_level?: string;
    }
  ): Observable<Manual> {
    return this.http.post<Manual>(
      `${this.apiUrl}/manuals/${manualId}/generate-from-video`,
      options,
      this.defaultOptions
    );
  }

  extractFrame(manualId: number, timestamp: number, description?: string): Observable<ManualImage> {
    return this.http.post<ManualImage>(`${this.apiUrl}/manuals/${manualId}/extract-frame`, {
      timestamp,
      description
    }, this.defaultOptions);
  }

  uploadCustomImage(manualId: number, file: File, description?: string): Observable<ManualImage> {
    const formData = new FormData();
    formData.append('file', file);
    if (description) {
      formData.append('description', description);
    }
    return this.http.post<ManualImage>(`${this.apiUrl}/manuals/${manualId}/upload-image`, formData, this.defaultOptions);
  }

  updateImageMeta(manualId: number, imageId: number, data: { description?: string; sort_order?: number }): Observable<ManualImage> {
    return this.http.patch<ManualImage>(`${this.apiUrl}/manuals/${manualId}/images/${imageId}`, data, this.defaultOptions);
  }

  deleteImage(manualId: number, imageId: number): Observable<any> {
    return this.http.delete<any>(`${this.apiUrl}/manuals/${manualId}/images/${imageId}`, this.defaultOptions);
  }

  updateImage(manualId: number, imageId: number, blob: Blob): Observable<ManualImage> {
    const formData = new FormData();
    formData.append('file', blob, `edited_image_${imageId}.png`);
    return this.http.post<ManualImage>(`${this.apiUrl}/manuals/${manualId}/images/${imageId}/update`, formData, this.defaultOptions);
  }

  refineManual(manualId: number, instruction: string, currentContent: string, modelName: string): Observable<{ refined_content: string; revision_id?: number }> {
    return this.http.post<{ refined_content: string; revision_id?: number }>(`${this.apiUrl}/manuals/${manualId}/refine`, {
      instruction,
      current_content: currentContent,
      model_name: modelName
    }, this.defaultOptions);
  }

  getPdfUrl(id: number): string {
    return `${this.apiUrl}/manuals/${id}/pdf`;
  }

  getHtmlUrl(id: number): string {
    return `${this.apiUrl}/manuals/${id}/html`;
  }

  getMarkdownUrl(id: number): string {
    return `${this.apiUrl}/manuals/${id}/markdown`;
  }

  getMediaUrl(relativePath: string): string {
    const normalizedPath = (relativePath || '').replace(/\\/g, '/');
    const cleanPath = normalizedPath.replace(/^\/?(api\/media\/)?/, '');
    return `${this.baseUrl}/api/media/${cleanPath}`;
  }

  // Backup & Restore APIs
  getBackups(): Observable<BackupItem[]> {
    return this.http.get<BackupItem[]>(`${this.apiUrl}/backups`, this.defaultOptions);
  }

  createBackup(): Observable<BackupItem> {
    return this.http.post<BackupItem>(`${this.apiUrl}/backups`, {}, this.defaultOptions);
  }

  getBackupDownloadUrl(filename: string): string {
    return `${this.apiUrl}/backups/${encodeURIComponent(filename)}/download`;
  }

  restoreBackup(filename: string): Observable<BackupRestoreResult> {
    return this.http.post<BackupRestoreResult>(`${this.apiUrl}/backups/${encodeURIComponent(filename)}/restore`, {}, this.defaultOptions);
  }

  restoreFromUploadedBackup(file: File): Observable<BackupRestoreResult> {
    const formData = new FormData();
    formData.append('file', file);
    return this.http.post<BackupRestoreResult>(`${this.apiUrl}/backups/restore-upload`, formData, this.defaultOptions);
  }

  deleteBackup(filename: string): Observable<{ message: string }> {
    return this.http.delete<{ message: string }>(`${this.apiUrl}/backups/${encodeURIComponent(filename)}`, this.defaultOptions);
  }
}
