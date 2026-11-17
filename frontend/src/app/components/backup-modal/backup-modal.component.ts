import { Component, EventEmitter, Input, OnInit, OnChanges, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, BackupItem } from '../../services/api.service';
import {
  LucideAngularModule,
  Database,
  Download,
  Upload,
  RotateCcw,
  Trash2,
  Plus,
  CheckCircle2,
  AlertCircle,
  X,
  HardDrive,
  Video,
  Image,
  FileText,
  ShieldCheck
} from 'lucide-angular';

@Component({
  selector: 'app-backup-modal',
  standalone: true,
  imports: [CommonModule, FormsModule, LucideAngularModule],
  templateUrl: './backup-modal.component.html',
  styleUrls: ['./backup-modal.component.css']
})
export class BackupModalComponent implements OnInit, OnChanges {
  @Input() isOpen = false;
  @Output() close = new EventEmitter<void>();
  @Output() restored = new EventEmitter<void>();

  backups: BackupItem[] = [];
  isLoading = false;
  isCreating = false;
  isRestoring = false;
  operatingFilename: string | null = null;
  selectedUploadFile: File | null = null;

  errorMessage = '';
  successMessage = '';

  // Icons
  DatabaseIcon = Database;
  DownloadIcon = Download;
  UploadIcon = Upload;
  RestoreIcon = RotateCcw;
  TrashIcon = Trash2;
  PlusIcon = Plus;
  CheckCircleIcon = CheckCircle2;
  AlertIcon = AlertCircle;
  CloseIcon = X;
  HardDriveIcon = HardDrive;
  VideoIcon = Video;
  ImageIcon = Image;
  FileTextIcon = FileText;
  ShieldIcon = ShieldCheck;

  constructor(private apiService: ApiService) {}

  ngOnInit(): void {
    if (this.isOpen) {
      this.loadBackups();
    }
  }

  ngOnChanges(): void {
    // モーダルが開かれたタイミングで常に最新のバックアップ一覧を取得する
    if (this.isOpen) {
      this.loadBackups();
    }
  }

  loadBackups(): void {
    this.isLoading = true;
    this.errorMessage = '';
    this.apiService.getBackups().subscribe({
      next: (items) => {
        this.backups = items;
        this.isLoading = false;
      },
      error: (err) => {
        console.error(err);
        this.errorMessage = err.error?.detail || 'バックアップ一覧の取得に失敗しました。';
        this.isLoading = false;
      }
    });
  }

  createNewBackup(): void {
    this.isCreating = true;
    this.errorMessage = '';
    this.successMessage = '';

    this.apiService.createBackup().subscribe({
      next: (created) => {
        this.isCreating = false;
        this.successMessage = `バックアップ「${created.filename}」を作成しました（手順書: ${created.manual_count ?? 0}件 / 動画: ${created.video_count ?? 0}件 / 画像: ${created.image_count ?? 0}件）。`;
        this.loadBackups();
      },
      error: (err) => {
        this.isCreating = false;
        this.errorMessage = err.error?.detail || 'バックアップの作成中にエラーが発生しました。';
      }
    });
  }

  downloadBackup(item: BackupItem, event: Event): void {
    event.stopPropagation();
    const downloadUrl = this.apiService.getBackupDownloadUrl(item.filename);
    window.open(downloadUrl, '_blank');
  }

  restoreFromItem(item: BackupItem, event: Event): void {
    event.stopPropagation();
    const confirmMsg =
      `バックアップ「${item.filename}」からデータを復元しますか？\n\n` +
      `⚠️ 現在のDBデータおよび動画・画像ファイルは、このバックアップ時点の状態に上書きされます。`;
    if (!confirm(confirmMsg)) {
      return;
    }

    this.isRestoring = true;
    this.operatingFilename = item.filename;
    this.errorMessage = '';
    this.successMessage = '';

    this.apiService.restoreBackup(item.filename).subscribe({
      next: (res) => {
        this.isRestoring = false;
        this.operatingFilename = null;
        this.successMessage = `${res.message}（復元動画: ${res.restored_videos}件 / 復元画像: ${res.restored_images}件）`;
        // 復元後の最新データをダッシュボードに即座に反映させるためイベントを発火する
        this.restored.emit();
      },
      error: (err) => {
        this.isRestoring = false;
        this.operatingFilename = null;
        this.errorMessage = err.error?.detail || 'バックアップからの復元に失敗しました。';
      }
    });
  }

  deleteBackupItem(item: BackupItem, event: Event): void {
    event.stopPropagation();
    if (!confirm(`バックアップファイル「${item.filename}」をサーバーから削除しますか？`)) {
      return;
    }

    this.operatingFilename = item.filename;
    this.errorMessage = '';
    this.successMessage = '';

    this.apiService.deleteBackup(item.filename).subscribe({
      next: () => {
        this.operatingFilename = null;
        this.successMessage = `バックアップ「${item.filename}」を削除しました。`;
        this.loadBackups();
      },
      error: (err) => {
        this.operatingFilename = null;
        this.errorMessage = err.error?.detail || 'バックアップの削除に失敗しました。';
      }
    });
  }

  onUploadFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files.length > 0) {
      this.selectedUploadFile = input.files[0];
      this.errorMessage = '';
    }
  }

  restoreFromUploadedFile(): void {
    if (!this.selectedUploadFile) {
      this.errorMessage = '復元するバックアップファイル（.tar.gz）を選択してください。';
      return;
    }

    if (!this.selectedUploadFile.name.endsWith('.tar.gz')) {
      this.errorMessage = 'バックアップファイルは .tar.gz 形式である必要があります。';
      return;
    }

    const confirmMsg =
      `選択したファイル「${this.selectedUploadFile.name}」からデータを復元しますか？\n\n` +
      `⚠️ 現在のDBデータおよび動画・画像ファイルは上書きされます。`;
    if (!confirm(confirmMsg)) {
      return;
    }

    this.isRestoring = true;
    this.errorMessage = '';
    this.successMessage = '';

    this.apiService.restoreFromUploadedBackup(this.selectedUploadFile).subscribe({
      next: (res) => {
        this.isRestoring = false;
        this.selectedUploadFile = null;
        this.successMessage = `${res.message}（復元動画: ${res.restored_videos}件 / 復元画像: ${res.restored_images}件）`;
        this.restored.emit();
      },
      error: (err) => {
        this.isRestoring = false;
        this.errorMessage = err.error?.detail || 'アップロードされたファイルからの復元に失敗しました。';
      }
    });
  }

  formatBytes(bytes: number): string {
    if (!bytes || bytes === 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
    const val = bytes / Math.pow(1024, i);
    return `${val.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
  }

  closeModal(): void {
    if (this.isCreating || this.isRestoring) {
      return;
    }
    this.errorMessage = '';
    this.successMessage = '';
    this.selectedUploadFile = null;
    this.close.emit();
  }
}
