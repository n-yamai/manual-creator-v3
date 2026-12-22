import { Component, OnInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterModule } from '@angular/router';
import { ApiService, Manual, AiModel } from '../../services/api.service';
import { UiService } from '../../services/ui.service';
import {
  LucideAngularModule,
  ArrowLeft,
  Upload,
  Sparkles,
  AlertCircle,
  FileVideo,
  CheckCircle2,
  LayoutDashboard,
  Plus,
  FileText,
  Key,
  Settings,
  Edit,
  Sun,
  Moon,
  ChevronLeft,
  ChevronRight,
  Sliders,
  BookOpen,
  CheckSquare,
  ShieldAlert,
  HelpCircle,
  Clock,
  Maximize2,
  Tag
} from 'lucide-angular';

@Component({
  selector: 'app-manual-creator',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule, LucideAngularModule],
  templateUrl: './manual-creator.component.html',
  styleUrls: ['./manual-creator.component.css']
})
export class ManualCreatorComponent implements OnInit, OnDestroy {
  selectedFile: File | null = null;
  videoPreviewUrl: string | null = null;
  videoDurationSec: number | null = null;
  videoResolution: string | null = null;

  // 基本メタ設定（任意）
  customTitle = '';
  selectedCategory = ''; // 空文字の場合はAIが自動判定
  customTags = '';

  // テンプレート・詳細度設定
  selectedTemplate: 'standard' | 'beginner' | 'checklist' | 'sop' = 'standard';
  selectedDetailLevel: 'concise' | 'normal' | 'detailed' = 'normal';

  promptInstruction = '';
  selectedModel = '';
  uploadProgress = 0;
  isUploading = false;
  isGenerating = false;
  isImportingHtml = false;
  errorMessage = '';
  recentManuals: Manual[] = [];
  isLoadingModels = false;
  activeKeyLabel: string | null = null;

  categories = [
    '業務手順',
    'システム操作',
    'オンボーディング',
    'トラブルシューティング',
    'セキュリティ・管理'
  ];

  templates = [
    {
      id: 'standard' as const,
      name: '標準ステップ手順書',
      badge: 'バランス推奨',
      desc: '概要・事前準備・ステップ別操作手順・確認ポイントを分かりやすく構造化します。'
    },
    {
      id: 'beginner' as const,
      name: '新人・初心者向け丁寧ガイド',
      badge: '研修・教育向け',
      desc: '専門用語の噛み砕いた解説や「なぜそうするか」「操作後の正しい画面状態」を手厚く記述します。'
    },
    {
      id: 'checklist' as const,
      name: 'クイックチェックリスト',
      badge: '現場確認向け',
      desc: '実務中に素早くチェックできる `- [ ]` 確認リストと要点中心のシャープな構成にします。'
    },
    {
      id: 'sop' as const,
      name: '標準作業手順書 (SOP)',
      badge: '品質管理・監査向け',
      desc: '目的・適用範囲・前提条件・標準手順・異常時の判断基準とエスカレーションを厳密に記述します。'
    }
  ];

  detailLevels = [
    { id: 'concise' as const, label: '⚡ 簡潔（要点中心）', desc: '短い文で素早く読める構成' },
    { id: 'normal' as const, label: '⚖️ 標準（推奨）', desc: '手順と補足をバランスよく記述' },
    { id: 'detailed' as const, label: '🔍 詳細（網羅的）', desc: '入力例や注意点まで徹底解説' }
  ];

  quickPromptChips = [
    '⌨️ ショートカットキーやボタン位置を明記',
    '⚠️ 誤操作しやすい注意点を強調',
    '🔒 セキュリティ・個人情報保護の注意喚起を追加',
    '💡 各ステップの最後に完了確認ポイントを追加',
    '🌐 英語UIの表示項目に日本語訳を併記'
  ];

  // 設定画面で有効化されたAIモデル一覧（初期状態は空とし、APIから動的に取得する）
  aiModels: AiModel[] = [];

  // Icons
  ArrowLeftIcon = ArrowLeft;
  UploadIcon = Upload;
  SparklesIcon = Sparkles;
  AlertIcon = AlertCircle;
  VideoFileIcon = FileVideo;
  CheckIcon = CheckCircle2;
  DashboardIcon = LayoutDashboard;
  PlusIcon = Plus;
  FileTextIcon = FileText;
  KeyIcon = Key;
  SettingsIcon = Settings;
  EditIcon = Edit;
  SunIcon = Sun;
  MoonIcon = Moon;
  ChevronLeftIcon = ChevronLeft;
  ChevronRightIcon = ChevronRight;
  SlidersIcon = Sliders;
  BookOpenIcon = BookOpen;
  CheckSquareIcon = CheckSquare;
  ShieldAlertIcon = ShieldAlert;
  HelpCircleIcon = HelpCircle;
  ClockIcon = Clock;
  MaximizeIcon = Maximize2;
  TagIcon = Tag;

  constructor(
    private apiService: ApiService,
    public uiService: UiService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.apiService.getManuals().subscribe({
      next: (data) => this.recentManuals = data.slice(0, 5),
      error: (err) => console.error(err)
    });
    this.loadModels();
    this.loadKeyStatus();
  }

  ngOnDestroy(): void {
    this.revokePreviewUrl();
  }

  loadKeyStatus(): void {
    this.apiService.getApiKeysStatus().subscribe({
      next: (res) => {
        this.activeKeyLabel = res.active_label || (res.keys && res.keys.length > 0 ? res.keys[0].label : (res.using_fallback ? 'システム標準' : null));
      },
      error: () => {}
    });
  }

  loadModels(): void {
    this.isLoadingModels = true;
    this.apiService.getModels().subscribe({
      next: (models) => {
        this.isLoadingModels = false;
        this.aiModels = models || [];
        if (this.aiModels.length > 0) {
          const exists = this.aiModels.some(m => m.id === this.selectedModel);
          if (!exists) {
            this.selectedModel = this.aiModels[0].id;
          }
        } else {
          this.selectedModel = '';
        }
      },
      error: (err) => {
        this.isLoadingModels = false;
        this.aiModels = [];
        this.selectedModel = '';
        console.error('Failed to load models:', err);
      }
    });
  }

  selectModel(modelId: string): void {
    this.selectedModel = modelId;
  }

  addPromptChip(chipText: string): void {
    const clean = chipText.replace(/^[^\s]+\s/, '');
    if (this.promptInstruction.includes(clean)) return;
    this.promptInstruction = this.promptInstruction.trim()
      ? `${this.promptInstruction.trim()}\n・${clean}してください。`
      : `・${clean}してください。`;
  }

  private setVideoFile(file: File): void {
    this.revokePreviewUrl();
    this.selectedFile = file;
    this.errorMessage = '';
    this.videoPreviewUrl = URL.createObjectURL(file);
    this.videoDurationSec = null;
    this.videoResolution = null;
  }

  clearSelectedFile(event: Event): void {
    event.stopPropagation();
    this.revokePreviewUrl();
    this.selectedFile = null;
    this.videoDurationSec = null;
    this.videoResolution = null;
  }

  private revokePreviewUrl(): void {
    if (this.videoPreviewUrl) {
      URL.revokeObjectURL(this.videoPreviewUrl);
      this.videoPreviewUrl = null;
    }
  }

  onPreviewVideoMetadata(event: Event): void {
    const video = event.target as HTMLVideoElement;
    if (video) {
      if (video.duration && !isNaN(video.duration)) {
        this.videoDurationSec = Math.round(video.duration);
      }
      if (video.videoWidth && video.videoHeight) {
        this.videoResolution = `${video.videoWidth} × ${video.videoHeight}`;
      }
    }
  }

  formatDuration(seconds: number | null): string {
    if (seconds === null || seconds === undefined) return '--:--';
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}分${secs < 10 ? '0' : ''}${secs}秒`;
  }

  onFileSelected(event: any): void {
    const file = event.target.files[0];
    if (file) {
      this.setVideoFile(file);
    }
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    const file = event.dataTransfer?.files[0];
    if (file && file.type.startsWith('video/')) {
      this.setVideoFile(file);
    } else {
      this.errorMessage = '動画ファイル (MP4, MOV, WebM など) をドラッグ＆ドロップしてください。';
    }
  }

  onHtmlImportSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (!input.files || input.files.length === 0) return;

    const file = input.files[0];
    this.isImportingHtml = true;
    this.errorMessage = '';

    this.apiService.importHtmlManual(file, {
      title: this.customTitle || undefined,
      category: this.selectedCategory || undefined,
      tags: this.customTags || undefined
    }).subscribe({
      next: (createdManual) => {
        this.isImportingHtml = false;
        input.value = '';
        this.uiService.showToast(`HTML手順書「${createdManual.title}」を読み込みました`, 'success');
        this.router.navigate(['/edit', createdManual.id]);
      },
      error: (err) => {
        this.isImportingHtml = false;
        input.value = '';
        const apiDetail = err.error?.detail;
        this.errorMessage = (apiDetail && typeof apiDetail === 'string')
          ? apiDetail
          : 'HTML手順書の読み込みに失敗しました。ファイル形式をご確認ください。';
        console.error(err);
      }
    });
  }

  createManualWithoutAi(): void {
    if (!this.selectedFile) {
      this.errorMessage = '動画ファイルを選択してください。';
      return;
    }

    this.isUploading = true;
    this.uploadProgress = 0;
    this.errorMessage = '';

    this.apiService.uploadVideoWithOptions({
      file: this.selectedFile,
      title: this.customTitle,
      category: this.selectedCategory || '業務手順',
      tags: this.customTags,
      templateType: this.selectedTemplate,
      skipAi: true
    }).subscribe({
      next: (res) => {
        if (res.status === 'progress') {
          this.uploadProgress = res.progress || 0;
          if (this.uploadProgress === 100) {
            this.isUploading = false;
          }
        } else if (res.status === 'completed' && res.body) {
          this.isUploading = false;
          this.uiService.showToast('動画を保存し、手動編集モードで開きました。', 'success');
          this.router.navigate(['/edit', res.body.id]);
        }
      },
      error: (err) => {
        this.isUploading = false;
        const apiDetail = err.error?.detail;
        this.errorMessage = (apiDetail && typeof apiDetail === 'string')
          ? apiDetail
          : '動画のアップロード中にエラーが発生しました。ネットワーク接続をご確認ください。';
        console.error(err);
      }
    });
  }

  generateManual(): void {
    if (!this.selectedFile) {
      this.errorMessage = '動画ファイルを選択してください。';
      return;
    }

    if (!this.selectedModel) {
      this.errorMessage = '使用するAIモデルが選択されていません。設定画面からAIモデルのダウンロードおよび使用モデルの設定を行ってください。';
      return;
    }

    this.isUploading = true;
    this.uploadProgress = 0;
    this.errorMessage = '';

    this.apiService.uploadVideoWithOptions({
      file: this.selectedFile,
      title: this.customTitle,
      category: this.selectedCategory,
      tags: this.customTags,
      templateType: this.selectedTemplate,
      detailLevel: this.selectedDetailLevel,
      promptInstruction: this.promptInstruction,
      modelName: this.selectedModel,
      skipAi: false
    }).subscribe({
      next: (res) => {
        if (res.status === 'progress') {
          this.uploadProgress = res.progress || 0;
          if (this.uploadProgress === 100) {
            this.isUploading = false;
            this.isGenerating = true;
          }
        } else if (res.status === 'completed' && res.body) {
          this.isGenerating = false;
          this.uiService.showToast('AIによる手順書の自動生成が完了しました！', 'success');
          this.router.navigate(['/edit', res.body.id]);
        }
      },
      error: (err) => {
        this.isUploading = false;
        this.isGenerating = false;
        const apiDetail = err.error?.detail;
        this.errorMessage = (apiDetail && typeof apiDetail === 'string')
          ? apiDetail
          : '手順書の生成中にエラーが発生しました。APIキー設定やネットワーク接続をご確認ください。';
        console.error(err);
      }
    });
  }
}
