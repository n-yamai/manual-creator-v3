import { Component, OnInit, ViewChild, ElementRef, HostListener } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterModule } from '@angular/router';
import {
  ApiService,
  Manual,
  ManualImage,
  ManualRevision,
  AiModel
} from '../../services/api.service';
import { UiService } from '../../services/ui.service';
import { formatMarkdownDecorations } from '../../utils/markdown-formatter';
import { MarkdownModule } from 'ngx-markdown';
import {
  LucideAngularModule,
  ArrowLeft,
  Save,
  Download,
  FileText,
  Code,
  Video,
  Play,
  Image as ImageIcon,
  Check,
  Eye,
  Edit2,
  Camera,
  Plus,
  Trash2,
  ChevronDown,
  FileCode,
  Pause,
  RotateCcw,
  RotateCw,
  Crop,
  Square,
  Circle,
  MoveRight,
  Maximize2,
  Minimize2,
  Undo2,
  Redo2,
  X,
  Sparkles,
  Wand2,
  Upload,
  Key,
  Settings,
  Star,
  Copy,
  Clock,
  History,
  List,
  CheckSquare,
  AlertTriangle,
  Info,
  Type,
  Hash,
  Grid,
  Printer,
  Sun,
  Moon,
  Tag,
  Layers
} from 'lucide-angular';

export interface TocItem {
  level: number;
  text: string;
}

export type CanvasTool = 'rect' | 'circle' | 'arrow' | 'badge' | 'text' | 'highlight' | 'mosaic' | 'crop';
export type WorkspaceLayout = 'standard' | 'focus-write' | 'focus-media' | 'focus-preview' | 'custom';
export type ImageSortMode = 'default' | 'content-order' | 'timestamp-asc' | 'timestamp-desc' | 'newest';

const IMAGE_SORT_STORAGE_KEY = 'manualai_image_sort_mode';
const EXPORT_TOC_STORAGE_KEY = 'manualai_export_include_toc';
const EXPORT_HTML_TOC_STYLE_STORAGE_KEY = 'manualai_export_html_toc_style';

@Component({
  selector: 'app-manual-editor',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule, MarkdownModule, LucideAngularModule],
  templateUrl: './manual-editor.component.html',
  styleUrls: ['./manual-editor.component.css']
})
export class ManualEditorComponent implements OnInit {
  manualId!: number;
  manual!: Manual;
  loading = true;
  saving = false;
  saveSuccess = false;
  isDirty = false;
  isExtracting = false;
  error = '';

  // ドロップダウン・モーダル開閉状態
  isExportDropdownOpen = false;
  includeTocInExport = true;
  htmlTocStyle: 'top' | 'sidebar' = 'top';
  isRevisionModalOpen = false;
  isAiVideoModalOpen = false;
  isVideoFullscreen = false;
  isImageEditorFullscreen = false;
  isImageDragOver = false;

  // 画像一覧の並び替えモード
  imageSortMode: ImageSortMode = 'default';
  imageSortOptions: { value: ImageSortMode; label: string }[] = [
    { value: 'default', label: '登録順（デフォルト）' },
    { value: 'content-order', label: '手順書への貼り付け順' },
    { value: 'timestamp-asc', label: 'タイムスタンプ順（早い順）' },
    { value: 'timestamp-desc', label: 'タイムスタンプ順（遅い順）' },
    { value: 'newest', label: '追加が新しい順' }
  ];

  // レイアウト・パネル表示状態（執筆スタイルに応じた柔軟な画面構成を実現するため）
  workspaceLayout: WorkspaceLayout = 'standard';
  showVideoPanel = true;
  showImagesPanel = true;
  showEditorColumn = true;
  showAiRefinePanel = true;
  showPreviewPanel = true;
  showTocOutline = true;

  // カテゴリ・ステータス選択肢
  categoryOptions = [
    '業務システム',
    'インフラ・開発',
    'セキュリティ',
    'バックオフィス',
    'オンボーディング',
    'トラブルシューティング',
    '未分類'
  ];

  statusOptions: { value: 'draft' | 'review' | 'published'; label: string }[] = [
    { value: 'draft', label: '下書き' },
    { value: 'review', label: 'レビュー中' },
    { value: 'published', label: '公開済' }
  ];

  // バージョン履歴（誤編集からの安全なロールバックを提供するため）
  revisions: ManualRevision[] = [];
  selectedRevision: ManualRevision | null = null;
  isLoadingRevisions = false;
  isRestoringRevision = false;

  // 手動作成後のAI自動生成用状態
  aiVideoTemplate = 'standard';
  aiVideoDetailLevel = 'normal';
  aiVideoPrompt = '';
  isGeneratingFromVideo = false;

  // AIモデル選択状態（設定画面で指定された使用モデルを動的に取得する）
  aiModels: AiModel[] = [];
  selectedRefineModel = '';
  isLoadingModels = false;

  // モバイル用タブ切り替え
  activeTab: 'edit' | 'preview' = 'edit';

  // キャプション編集中の画像ID
  editingCaptionImageId: number | null = null;

  @ViewChild('videoPlayer') videoPlayer!: ElementRef<HTMLVideoElement>;
  @ViewChild('exportDropdownRef') exportDropdownRef!: ElementRef;
  @ViewChild('editorTextarea') editorTextarea!: ElementRef<HTMLTextAreaElement>;

  // Lucideアイコン定義
  KeyIcon = Key;
  SettingsIcon = Settings;
  ArrowLeftIcon = ArrowLeft;
  SaveIcon = Save;
  DownloadIcon = Download;
  FileTextIcon = FileText;
  SparklesIcon = Sparkles;
  WandIcon = Wand2;
  CodeIcon = Code;
  VideoIcon = Video;
  PlayIcon = Play;
  ImageIcon = ImageIcon;
  CheckIcon = Check;
  EyeIcon = Eye;
  EditIcon = Edit2;
  CameraIcon = Camera;
  PlusIcon = Plus;
  UploadIcon = Upload;
  TrashIcon = Trash2;
  ChevronDownIcon = ChevronDown;
  Maximize2Icon = Maximize2;
  MinimizeIcon = Minimize2;
  FileCodeIcon = FileCode;
  PauseIcon = Pause;
  RotateCcwIcon = RotateCcw;
  RotateCwIcon = RotateCw;
  CropIcon = Crop;
  SquareIcon = Square;
  CircleIcon = Circle;
  ArrowIcon = MoveRight;
  UndoIcon = Undo2;
  RedoIcon = Redo2;
  XIcon = X;
  CloseIcon = X;
  StarIcon = Star;
  CopyIcon = Copy;
  ClockIcon = Clock;
  HistoryIcon = History;
  ListIcon = List;
  CheckSquareIcon = CheckSquare;
  AlertTriangleIcon = AlertTriangle;
  InfoIcon = Info;
  TypeIcon = Type;
  HashIcon = Hash;
  GridIcon = Grid;
  PrinterIcon = Printer;
  SunIcon = Sun;
  MoonIcon = Moon;
  TagIcon = Tag;
  LayersIcon = Layers;

  isUploadingCustomImage = false;
  hoverPreviewImage: ManualImage | null = null;

  // 動画プレイヤー制御状態
  videoDuration = 0;
  videoCurrentTime = 0;
  seekerValue = 0;
  isPlaying = false;
  playbackRate = 1.0;
  playbackRates = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0];
  isUserSeeking = false;
  isSeekingVideo = false;
  private wasPlayingBeforeSeek = false;

  activeKeyLabel: string | null = null;

  // AI補正用プロパティ
  refineInstruction = '';
  isRefining = false;
  refineError = '';
  refineSuccessMessage = '';

  presetInstructions = [
    { label: '⚠️ 注意点を追加', prompt: '各操作手順の前に、`> [!WARNING]` コールアウト記法を用いてセキュリティや安全上の注意点をわかりやすく追記してください。' },
    { label: '🔰 初心者向けに平易化', prompt: '専門用語をわかりやすい言葉に噛み砕き、初めて操作する担当者でも迷わない丁寧な表現と補足（`> [!TIP]`）にリライトしてください。' },
    { label: '☑️ チェックリスト化', prompt: '各手順の完了確認ができるよう、重要な確認項目に `- [ ] ` のMarkdownチェックリスト記法を追加して整理してください。' },
    { label: '🔍 誤字脱字・表現校正', prompt: '誤字脱字をチェック・修正し、業務標準手順書（SOP）として自然で統一感のある敬体表現に校正してください。' }
  ];

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private apiService: ApiService,
    public uiService: UiService
  ) {}

  ngOnInit(): void {
    this.restoreImageSortMode();
    this.restoreExportTocOption();
    const idParam = this.route.snapshot.paramMap.get('id');
    if (idParam) {
      this.manualId = parseInt(idParam, 10);
      this.loadManual();
      this.loadModels();
      this.loadKeyStatus();
      this.loadRevisions();
    } else {
      this.error = '無効な手順書IDです。';
      this.loading = false;
    }
  }

  // キーボードショートカット (Cmd+S / Ctrl+S 保存、Esc 全画面解除、動画全画面時の再生/コマ送り)
  @HostListener('window:keydown', ['$event'])
  onKeyDown(event: KeyboardEvent): void {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
      event.preventDefault();
      if (!this.saving && this.manual) {
        this.saveManual();
      }
      return;
    }

    if (event.key === 'Escape') {
      if (this.isVideoFullscreen) {
        event.preventDefault();
        this.isVideoFullscreen = false;
        return;
      }
      if (this.isImageEditorFullscreen) {
        event.preventDefault();
        this.isImageEditorFullscreen = false;
        return;
      }
    }

    // 動画全画面表示中は、入力要素にフォーカスがない場合にキーボードで再生・コマ送りを可能にする
    if (this.isVideoFullscreen) {
      const target = event.target as HTMLElement | null;
      const tagName = target?.tagName?.toLowerCase();
      if (tagName === 'input' || tagName === 'textarea' || tagName === 'select') {
        return;
      }
      if (event.key === ' ') {
        event.preventDefault();
        this.togglePlay();
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        this.skipSeconds(event.shiftKey ? -1 : -0.2);
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        this.skipSeconds(event.shiftKey ? 1 : 0.2);
      }
    }
  }

  toggleVideoFullscreen(): void {
    this.isVideoFullscreen = !this.isVideoFullscreen;
  }

  toggleImageEditorFullscreen(): void {
    this.isImageEditorFullscreen = !this.isImageEditorFullscreen;
  }

  private restoreImageSortMode(): void {
    try {
      const saved = localStorage.getItem(IMAGE_SORT_STORAGE_KEY) as ImageSortMode | null;
      if (saved && this.imageSortOptions.some(opt => opt.value === saved)) {
        this.imageSortMode = saved;
      }
    } catch {
      // ストレージ利用不可環境ではデフォルト値のまま継続
    }
  }

  onImageSortModeChange(mode: ImageSortMode): void {
    this.imageSortMode = mode;
    try {
      localStorage.setItem(IMAGE_SORT_STORAGE_KEY, mode);
    } catch {
      // ストレージ利用不可時は無視
    }
  }

  private restoreExportTocOption(): void {
    try {
      const saved = localStorage.getItem(EXPORT_TOC_STORAGE_KEY);
      if (saved === 'false') {
        this.includeTocInExport = false;
      } else if (saved === 'true') {
        this.includeTocInExport = true;
      }
      const savedStyle = localStorage.getItem(EXPORT_HTML_TOC_STYLE_STORAGE_KEY);
      if (savedStyle === 'sidebar' || savedStyle === 'top') {
        this.htmlTocStyle = savedStyle;
      }
    } catch {
      // ストレージ利用不可時はデフォルト値を維持
    }
  }

  onExportTocOptionChange(includeToc: boolean): void {
    this.includeTocInExport = includeToc;
    try {
      localStorage.setItem(EXPORT_TOC_STORAGE_KEY, includeToc ? 'true' : 'false');
    } catch {
      // ストレージ利用不可時は無視
    }
  }

  onHtmlTocStyleChange(style: 'top' | 'sidebar'): void {
    this.htmlTocStyle = style;
    try {
      localStorage.setItem(EXPORT_HTML_TOC_STYLE_STORAGE_KEY, style);
    } catch {
      // ストレージ利用不可時は無視
    }
  }

  get selectedRefineModelInfo(): AiModel | null {
    if (!this.selectedRefineModel || !this.aiModels || this.aiModels.length === 0) {
      return null;
    }
    return this.aiModels.find(m => m.id === this.selectedRefineModel) || null;
  }

  formatModelOptionLabel(model: AiModel): string {
    const prefix = model.is_recommended
      ? '★おすすめ | '
      : (model.suitability === 'unsuitable' ? '[非推奨] ' : '');
    const costShort = this.extractShortCostBadge(model.credit_cost_label);
    return `${prefix}${model.name} (${model.id})${costShort ? ' — ' + costShort : ''}`;
  }

  private extractShortCostBadge(label?: string | null): string {
    if (!label) return '';
    const starMatch = label.match(/[★☆]{5}/);
    if (starMatch) {
      return `消費:${starMatch[0]}`;
    }
    return '';
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent): void {
    if (this.isExportDropdownOpen) {
      this.isExportDropdownOpen = false;
    }
  }

  markDirty(): void {
    this.isDirty = true;
  }

  get isVideoPanelVisible(): boolean {
    return Boolean(this.manual?.video_path) && this.showVideoPanel;
  }

  get showMediaColumn(): boolean {
    return this.isVideoPanelVisible || this.showImagesPanel;
  }

  get visibleMainPanelCount(): number {
    return (this.showMediaColumn ? 1 : 0)
      + (this.showEditorColumn ? 1 : 0)
      + (this.showPreviewPanel ? 1 : 0);
  }

  get isVideoToggleDisabled(): boolean {
    return this.isVideoPanelVisible && !this.showImagesPanel && this.visibleMainPanelCount <= 1;
  }

  get isImagesToggleDisabled(): boolean {
    return this.showImagesPanel && !this.isVideoPanelVisible && this.visibleMainPanelCount <= 1;
  }

  private syncWorkspaceLayoutState(): void {
    // 個別トグル操作後も上部プリセットボタンのアクティブ表示が実態と矛盾しないよう同期する
    const allMediaShown = (!this.manual?.video_path || this.showVideoPanel) && this.showImagesPanel;
    const noMediaShown = !this.showMediaColumn;

    if (allMediaShown && this.showEditorColumn && this.showPreviewPanel) {
      this.workspaceLayout = 'standard';
    } else if (noMediaShown && this.showEditorColumn && this.showPreviewPanel) {
      this.workspaceLayout = 'focus-write';
    } else if (allMediaShown && this.showEditorColumn && !this.showPreviewPanel) {
      this.workspaceLayout = 'focus-media';
    } else if (noMediaShown && !this.showEditorColumn && this.showPreviewPanel) {
      this.workspaceLayout = 'focus-preview';
    } else {
      this.workspaceLayout = 'custom';
    }
  }

  setWorkspaceLayout(layout: WorkspaceLayout): void {
    this.workspaceLayout = layout;
    if (layout === 'standard') {
      this.showVideoPanel = true;
      this.showImagesPanel = true;
      this.showEditorColumn = true;
      this.showPreviewPanel = true;
    } else if (layout === 'focus-write') {
      this.showVideoPanel = false;
      this.showImagesPanel = false;
      this.isVideoFullscreen = false;
      this.showEditorColumn = true;
      this.showPreviewPanel = true;
    } else if (layout === 'focus-media') {
      this.showVideoPanel = true;
      this.showImagesPanel = true;
      this.showEditorColumn = true;
      this.showPreviewPanel = false;
    } else if (layout === 'focus-preview') {
      this.showVideoPanel = false;
      this.showImagesPanel = false;
      this.isVideoFullscreen = false;
      this.showEditorColumn = false;
      this.showPreviewPanel = true;
    }
  }

  setMobileTab(tab: 'edit' | 'preview'): void {
    this.activeTab = tab;
    // モバイル幅でタブを切り替えた際に対象パネルが非表示のまま空画面になるのを防ぐ
    if (tab === 'preview' && !this.showPreviewPanel) {
      this.showPreviewPanel = true;
      this.syncWorkspaceLayoutState();
    } else if (tab === 'edit' && !this.showEditorColumn && !this.showMediaColumn) {
      this.showEditorColumn = true;
      this.syncWorkspaceLayoutState();
    }
  }

  toggleAiRefinePanel(): void {
    if (!this.showEditorColumn) {
      // エディタ非表示中にAI補正ボタンを押した場合はエディタごと復帰させる
      this.showEditorColumn = true;
      this.showAiRefinePanel = true;
      this.syncWorkspaceLayoutState();
      return;
    }
    this.showAiRefinePanel = !this.showAiRefinePanel;
  }

  toggleEditorColumn(): void {
    if (this.showEditorColumn && this.visibleMainPanelCount <= 1) {
      return;
    }
    this.showEditorColumn = !this.showEditorColumn;
    this.syncWorkspaceLayoutState();
  }

  togglePreviewPanel(): void {
    if (this.showPreviewPanel && this.visibleMainPanelCount <= 1) {
      return;
    }
    this.showPreviewPanel = !this.showPreviewPanel;
    this.syncWorkspaceLayoutState();
  }

  toggleVideoPanel(): void {
    if (this.isVideoToggleDisabled) {
      return;
    }
    this.showVideoPanel = !this.showVideoPanel;
    if (!this.showVideoPanel) {
      this.isVideoFullscreen = false;
    }
    this.syncWorkspaceLayoutState();
  }

  toggleImagesPanel(): void {
    if (this.isImagesToggleDisabled) {
      return;
    }
    this.showImagesPanel = !this.showImagesPanel;
    this.syncWorkspaceLayoutState();
  }

  toggleExportDropdown(event: Event): void {
    event.stopPropagation();
    this.isExportDropdownOpen = !this.isExportDropdownOpen;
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
          const exists = this.aiModels.some(m => m.id === this.selectedRefineModel);
          if (!exists) {
            this.selectedRefineModel = this.aiModels[0].id;
          }
        } else {
          this.selectedRefineModel = '';
        }
      },
      error: (err) => {
        this.isLoadingModels = false;
        this.aiModels = [];
        this.selectedRefineModel = '';
        console.error('Failed to load models:', err);
      }
    });
  }

  loadManual(): void {
    this.loading = true;
    this.apiService.getManual(this.manualId).subscribe({
      next: (data) => {
        this.manual = data;
        if (!this.manual.category) this.manual.category = '未分類';
        if (!this.manual.status) this.manual.status = 'draft';
        if (this.manual.tags === undefined || this.manual.tags === null) this.manual.tags = '';
        this.isDirty = false;
        this.loading = false;
      },
      error: (err) => {
        this.error = '手順書の読み込みに失敗しました。バックエンドサーバーとの通信を確認してください。';
        this.loading = false;
        console.error(err);
      }
    });
  }

  loadRevisions(): void {
    this.isLoadingRevisions = true;
    this.apiService.getRevisions(this.manualId).subscribe({
      next: (revs) => {
        this.revisions = revs || [];
        this.isLoadingRevisions = false;
      },
      error: () => {
        this.isLoadingRevisions = false;
      }
    });
  }

  openRevisionModal(): void {
    this.loadRevisions();
    this.selectedRevision = this.revisions.length > 0 ? this.revisions[0] : null;
    this.isRevisionModalOpen = true;
  }

  closeRevisionModal(): void {
    this.isRevisionModalOpen = false;
    this.selectedRevision = null;
  }

  restoreSelectedRevision(rev: ManualRevision): void {
    const revLabel = rev.revision_number ?? rev.id;
    if (!confirm(`バージョン #${revLabel} (${rev.change_summary || '履歴'}) の状態に復元しますか？\n※現在の状態も自動的に履歴にバックアップされます。`)) {
      return;
    }
    this.isRestoringRevision = true;
    this.apiService.restoreRevision(this.manualId, rev.id).subscribe({
      next: (updated) => {
        this.manual = updated;
        this.isDirty = false;
        this.isRestoringRevision = false;
        this.closeRevisionModal();
        this.loadRevisions();
        this.uiService.showToast(`バージョン #${revLabel} を復元しました`, 'success');
      },
      error: (err) => {
        this.isRestoringRevision = false;
        this.uiService.showToast('バージョンの復元に失敗しました', 'error');
        console.error(err);
      }
    });
  }

  toggleFavorite(): void {
    if (!this.manual) return;
    this.apiService.toggleFavorite(this.manualId).subscribe({
      next: (updated) => {
        this.manual.is_favorite = updated.is_favorite;
        this.uiService.showToast(
          this.manual.is_favorite ? 'お気に入りに登録しました' : 'お気に入りを解除しました',
          'info',
          2000
        );
      },
      error: () => {
        this.uiService.showToast('お気に入り状態の更新に失敗しました', 'error');
      }
    });
  }

  saveManual(summary: string = 'エディタからの手動保存'): void {
    if (!this.manual) return;
    this.saving = true;
    this.saveSuccess = false;
    this.apiService.updateManual(this.manualId, {
      title: this.manual.title,
      content: this.manual.content,
      category: this.manual.category,
      tags: this.manual.tags,
      status: this.manual.status,
      is_favorite: this.manual.is_favorite,
      change_summary: summary
    }).subscribe({
      next: (updated) => {
        this.manual.title = updated.title;
        this.manual.content = updated.content;
        this.manual.category = updated.category;
        this.manual.tags = updated.tags;
        this.manual.status = updated.status;
        this.manual.updated_at = updated.updated_at;
        this.saving = false;
        this.saveSuccess = true;
        this.isDirty = false;
        this.loadRevisions();
        this.uiService.showToast('手順書を保存しました', 'success', 2500);
        setTimeout(() => (this.saveSuccess = false), 3000);
      },
      error: (err) => {
        this.uiService.showToast('保存に失敗しました。通信状態を確認してください。', 'error');
        this.saving = false;
        console.error(err);
      }
    });
  }

  // AI補正の実行
  setPresetInstruction(promptText: string): void {
    this.refineInstruction = promptText;
    this.refineError = '';
  }

  applyAiRefine(): void {
    if (!this.selectedRefineModel) {
      this.refineError = '使用するAIモデルが設定されていません。設定画面からAIモデルのダウンロードおよび使用モデルの設定を行ってください。';
      return;
    }

    if (!this.refineInstruction.trim()) {
      this.refineError = 'AIへの指示プロンプトを入力してください。';
      return;
    }

    if (!this.manual || !this.manual.content) {
      this.refineError = '修正対象の手順書本文がありません。';
      return;
    }

    this.isRefining = true;
    this.refineError = '';
    this.refineSuccessMessage = '';

    this.apiService.refineManual(this.manualId, this.refineInstruction, this.manual.content, this.selectedRefineModel).subscribe({
      next: (res) => {
        this.isRefining = false;
        if (res && res.refined_content) {
          this.manual.content = res.refined_content;
          this.isDirty = true;
          this.refineSuccessMessage = 'AIによる本文のブラッシュアップが完了しました！「保存」で確定できます。';
          this.uiService.showToast('AIによる本文補正が完了しました', 'success');
          setTimeout(() => {
            this.refineSuccessMessage = '';
          }, 5000);
        }
      },
      error: (err) => {
        this.isRefining = false;
        const apiDetail = err.error?.detail;
        this.refineError = typeof apiDetail === 'string'
          ? apiDetail
          : 'AIによる修正中にエラーが発生しました。APIキー設定や通信状況をご確認ください。';
        console.error(err);
      }
    });
  }

  // 既存動画からのAI自動生成（手動モード作成後のAI生成に対応するため）
  runGenerateFromVideo(): void {
    if (!this.selectedRefineModel) {
      this.uiService.showToast('使用するAIモデルが設定されていません。設定画面でモデルを設定してください。', 'error');
      return;
    }
    this.isGeneratingFromVideo = true;
    this.apiService.generateFromExistingVideo(this.manualId, {
      model_name: this.selectedRefineModel,
      template_type: this.aiVideoTemplate,
      detail_level: this.aiVideoDetailLevel,
      prompt_instruction: this.aiVideoPrompt
    }).subscribe({
      next: (updated) => {
        this.manual = updated;
        this.isGeneratingFromVideo = false;
        this.isAiVideoModalOpen = false;
        this.isDirty = false;
        this.loadRevisions();
        this.uiService.showToast('動画からのAI手順書生成が完了しました！', 'success');
      },
      error: (err) => {
        this.isGeneratingFromVideo = false;
        const msg = err.error?.detail || '動画からのAI生成に失敗しました。APIキー設定をご確認ください。';
        this.uiService.showToast(msg, 'error', 5000);
      }
    });
  }

  // --- Markdownクイック書式ツールバー機能 ---
  insertFormat(type: string): void {
    switch (type) {
      case 'h2':
        this.insertTextAtCursor('\n## 見出しタイトル\n');
        break;
      case 'h3':
        this.insertTextAtCursor('\n### サブ見出し\n');
        break;
      case 'bold':
        this.wrapSelectionWith('**', '**', '強調テキスト');
        break;
      case 'list':
        this.insertTextAtCursor('\n- 項目1\n- 項目2\n');
        break;
      case 'checklist':
        this.insertTextAtCursor('\n- [ ] 確認項目1\n- [ ] 確認項目2\n');
        break;
      case 'tip':
        this.insertTextAtCursor('\n> [!TIP]\n> ここに便利なヒントや補足ポイントを記述します。\n\n');
        break;
      case 'note':
        this.insertTextAtCursor('\n> [!NOTE]\n> ここに参考情報や前提条件を記述します。\n\n');
        break;
      case 'warning':
        this.insertTextAtCursor('\n> [!WARNING]\n> 操作ミスを防ぐための重要な注意点を記述します。\n\n');
        break;
      case 'caution':
        this.insertTextAtCursor('\n> [!CAUTION]\n> データ消失や重大なトラブルを防ぐ警告事項を記述します。\n\n');
        break;
      case 'table':
        this.insertTextAtCursor('\n| 項目名 | 設定値 / 内容 | 備考 |\n| :--- | :--- | :--- |\n| サンプルA | 100 | 標準設定 |\n| サンプルB | 200 | オプション |\n\n');
        break;
      case 'code':
        this.wrapSelectionWith('\n```\n', '\n```\n', 'コマンドまたはコード');
        break;
      case 'br':
        this.insertTextAtCursor('<br>\n');
        break;
      case 'pagebreak':
        this.insertPageBreak();
        break;
    }
  }

  private wrapSelectionWith(prefix: string, suffix: string, placeholder: string): void {
    if (!this.manual) return;
    const currentContent = this.manual.content || '';
    if (this.editorTextarea && this.editorTextarea.nativeElement) {
      const textarea = this.editorTextarea.nativeElement;
      const startPos = textarea.selectionStart ?? currentContent.length;
      const endPos = textarea.selectionEnd ?? startPos;
      const selected = currentContent.substring(startPos, endPos) || placeholder;
      const replacement = `${prefix}${selected}${suffix}`;
      this.insertTextAtCursor(replacement);
    } else {
      this.insertTextAtCursor(`${prefix}${placeholder}${suffix}`);
    }
  }

  // --- ドキュメント統計・自動目次 (TOC) 算出 ---
  get charCount(): number {
    return (this.manual?.content || '').length;
  }

  get stepCount(): number {
    const content = this.manual?.content || '';
    const headings = (content.match(/^#{2,3}\s+.+$/gm) || []).length;
    return headings > 0 ? headings : Math.max(1, (this.manual?.images?.length || 1));
  }

  get readingTimeMinutes(): number {
    return Math.max(1, Math.round(this.charCount / 500 + (this.manual?.images?.length || 0) * 0.25));
  }

  get tocItems(): TocItem[] {
    const content = this.manual?.content || '';
    const lines = content.split('\n');
    const items: TocItem[] = [];
    let inCodeBlock = false;

    for (const line of lines) {
      if (line.trim().startsWith('```')) {
        inCodeBlock = !inCodeBlock;
        continue;
      }
      if (inCodeBlock) continue;
      const match = line.match(/^(#{1,3})\s+(.+)$/);
      if (match) {
        items.push({
          level: match[1].length,
          text: match[2].replace(/\*\*/g, '').trim()
        });
      }
    }
    return items;
  }

  // 画像が現在Markdown本文中で参照されているかを判定する（未使用画像の整理をしやすくするため）
  isImageUsedInContent(img: ManualImage): boolean {
    return this.getImageContentPosition(img) !== Number.MAX_SAFE_INTEGER;
  }

  // 本文中で画像が最初に出現する文字位置を返す（貼り付け順ソートと使用中判定の共通ロジック）
  private getImageContentPosition(img: ManualImage): number {
    const content = this.manual?.content || '';
    if (!content || !img.image_path) return Number.MAX_SAFE_INTEGER;
    const filename = img.image_path.split('/').pop() || '';
    if (!filename) return Number.MAX_SAFE_INTEGER;
    const idx = content.indexOf(filename);
    return idx >= 0 ? idx : Number.MAX_SAFE_INTEGER;
  }

  // 本文中での貼り付け順（1始まりの連番）を返す。未使用画像は null
  getImageContentSequenceNumber(img: ManualImage): number | null {
    const pos = this.getImageContentPosition(img);
    if (pos === Number.MAX_SAFE_INTEGER) return null;

    const images = this.manual?.images || [];
    const usedPositions = images
      .map(item => ({ id: item.id, pos: this.getImageContentPosition(item) }))
      .filter(entry => entry.pos !== Number.MAX_SAFE_INTEGER)
      .sort((a, b) => a.pos - b.pos || a.id - b.id);

    const rank = usedPositions.findIndex(entry => entry.id === img.id);
    return rank >= 0 ? rank + 1 : null;
  }

  // 元の manual.images 配列を破壊せず、選択された並び替えモードに応じた表示用配列を返す
  get sortedImages(): ManualImage[] {
    const images = this.manual?.images || [];
    if (images.length <= 1) return images;

    const copied = [...images];
    switch (this.imageSortMode) {
      case 'content-order':
        return copied.sort((a, b) => {
          const posA = this.getImageContentPosition(a);
          const posB = this.getImageContentPosition(b);
          if (posA !== posB) return posA - posB;
          // どちらも未使用の場合はタイムスタンプ昇順 -> ID順
          const tsA = a.timestamp ?? Number.MAX_SAFE_INTEGER;
          const tsB = b.timestamp ?? Number.MAX_SAFE_INTEGER;
          if (tsA !== tsB) return tsA - tsB;
          return a.id - b.id;
        });

      case 'timestamp-asc':
        return copied.sort((a, b) => {
          const tsA = a.timestamp ?? Number.MAX_SAFE_INTEGER;
          const tsB = b.timestamp ?? Number.MAX_SAFE_INTEGER;
          if (tsA !== tsB) return tsA - tsB;
          return a.id - b.id;
        });

      case 'timestamp-desc':
        return copied.sort((a, b) => {
          const hasA = a.timestamp !== null && a.timestamp !== undefined;
          const hasB = b.timestamp !== null && b.timestamp !== undefined;
          if (hasA && !hasB) return -1;
          if (!hasA && hasB) return 1;
          if (hasA && hasB && a.timestamp !== b.timestamp) {
            return (b.timestamp as number) - (a.timestamp as number);
          }
          return b.id - a.id;
        });

      case 'newest':
        return copied.sort((a, b) => b.id - a.id);

      case 'default':
      default:
        return copied;
    }
  }

  // キャプション（説明文）のインライン保存
  saveImageCaption(img: ManualImage): void {
    this.editingCaptionImageId = null;
    this.apiService.updateImageMeta(this.manualId, img.id, { description: img.description || '' }).subscribe({
      next: () => {
        this.uiService.showToast('画像キャプションを更新しました', 'info', 2000);
      },
      error: () => {
        this.uiService.showToast('画像キャプションの更新に失敗しました', 'error');
      }
    });
  }

  // --- 動画プレイヤー制御 ---
  showHoverPreview(img: ManualImage, event: MouseEvent): void {
    this.hoverPreviewImage = img;
  }

  hideHoverPreview(): void {
    this.hoverPreviewImage = null;
  }

  onVideoLoadedMetadata(): void {
    if (this.videoPlayer && this.videoPlayer.nativeElement) {
      this.videoDuration = this.videoPlayer.nativeElement.duration || 0;
      this.videoPlayer.nativeElement.playbackRate = this.playbackRate;
    }
  }

  setPlaybackRate(rate: number): void {
    this.playbackRate = rate;
    if (this.videoPlayer && this.videoPlayer.nativeElement) {
      this.videoPlayer.nativeElement.playbackRate = rate;
    }
  }

  onVideoTimeUpdate(): void {
    if (this.videoPlayer && this.videoPlayer.nativeElement && !this.isUserSeeking && !this.isSeekingVideo) {
      const time = this.videoPlayer.nativeElement.currentTime || 0;
      this.videoCurrentTime = time;
      this.seekerValue = time;
    }
  }

  onVideoSeeking(): void {
    this.isSeekingVideo = true;
  }

  onVideoSeeked(): void {
    this.isSeekingVideo = false;
    if (this.videoPlayer && this.videoPlayer.nativeElement && !this.isUserSeeking) {
      const time = this.videoPlayer.nativeElement.currentTime || 0;
      this.videoCurrentTime = time;
      this.seekerValue = time;
    }
  }

  onVideoPlay(): void {
    this.isPlaying = true;
  }

  onVideoPause(): void {
    this.isPlaying = false;
  }

  togglePlay(): void {
    if (!this.videoPlayer || !this.videoPlayer.nativeElement) return;
    const video = this.videoPlayer.nativeElement;
    if (video.paused) {
      video.play().catch(e => console.log('Play failed:', e));
    } else {
      video.pause();
    }
  }

  onSliderSeekStart(): void {
    this.isUserSeeking = true;
    if (this.videoPlayer && this.videoPlayer.nativeElement) {
      this.wasPlayingBeforeSeek = !this.videoPlayer.nativeElement.paused;
    }
  }

  onSliderSeekInput(event: Event): void {
    this.isUserSeeking = true;
    const target = event.target as HTMLInputElement;
    const seconds = parseFloat(target.value);
    if (!isNaN(seconds)) {
      this.seekerValue = seconds;
      this.videoCurrentTime = seconds;
    }
  }

  onSliderSeekChange(event: Event): void {
    const target = event.target as HTMLInputElement;
    const seconds = parseFloat(target.value);
    if (!isNaN(seconds) && this.videoPlayer && this.videoPlayer.nativeElement) {
      this.isSeekingVideo = true;
      this.videoPlayer.nativeElement.currentTime = seconds;
      this.videoCurrentTime = seconds;
      this.seekerValue = seconds;

      if (this.wasPlayingBeforeSeek) {
        this.videoPlayer.nativeElement.play().catch(e => console.log('Resume failed:', e));
      }
    }
    setTimeout(() => {
      this.isUserSeeking = false;
    }, 250);
  }

  skipSeconds(seconds: number): void {
    if (!this.videoPlayer || !this.videoPlayer.nativeElement) return;
    const maxDur = this.videoDuration || this.videoPlayer.nativeElement.duration || 3600;
    const newTime = Math.max(0, Math.min(maxDur, this.videoCurrentTime + seconds));
    this.seekTo(newTime, false);
  }

  seekTo(seconds: number, autoPlay: boolean = true): void {
    if (this.videoPlayer && this.videoPlayer.nativeElement) {
      this.isSeekingVideo = true;
      this.videoPlayer.nativeElement.currentTime = seconds;
      this.videoCurrentTime = seconds;
      this.seekerValue = seconds;
      if (autoPlay) {
        this.videoPlayer.nativeElement.play().catch(e => console.log('Auto-play prevented:', e));
      }
      this.videoPlayer.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }

  getMarkerPositionPercent(timestamp: number | null): number {
    if (timestamp === null || timestamp === undefined || !this.videoDuration || this.videoDuration <= 0) {
      return 0;
    }
    return Math.min(100, Math.max(0, (timestamp / this.videoDuration) * 100));
  }

  onImageClick(img: ManualImage): void {
    if (img && img.timestamp !== null && img.timestamp !== undefined) {
      this.seekTo(img.timestamp, false);
    }
  }

  getVideoUrl(): string {
    if (!this.manual || !this.manual.video_path) return '';
    const videoPath = this.manual.video_path;
    const filename = videoPath.substring(videoPath.lastIndexOf('/') + 1);
    return this.apiService.getMediaUrl(`videos/${filename}`);
  }

  imageCacheBuster: number = Date.now();

  getAbsoluteImageUrl(relativePath: string): string {
    if (!relativePath) return '';
    const url = this.apiService.getMediaUrl(relativePath);
    const separator = url.includes('?') ? '&' : '?';
    return `${url}${separator}v=${this.imageCacheBuster}`;
  }

  // --- エクスポート & 共有アクション ---
  downloadPdf(): void {
    this.isExportDropdownOpen = false;
    window.open(this.apiService.getPdfUrl(this.manualId, this.includeTocInExport), '_blank');
  }

  downloadHtml(): void {
    this.isExportDropdownOpen = false;
    window.open(this.apiService.getHtmlUrl(this.manualId, this.includeTocInExport, this.htmlTocStyle), '_blank');
  }

  downloadMarkdown(): void {
    this.isExportDropdownOpen = false;
    window.open(this.apiService.getMarkdownUrl(this.manualId), '_blank');
  }

  copyMarkdownToClipboard(): void {
    this.isExportDropdownOpen = false;
    if (!this.manual?.content) return;
    navigator.clipboard.writeText(this.manual.content).then(() => {
      this.uiService.showToast('Markdown本文をクリップボードにコピーしました', 'success');
    });
  }

  printManual(): void {
    this.isExportDropdownOpen = false;
    window.print();
  }

  // プレビュー表示用に画像パス解決・コールアウト変換・改ページタグ変換を行う
  getFormattedContent(): string {
    if (!this.manual || !this.manual.content) {
      return '';
    }

    let content = this.manual.content;

    // 1. 任意のポート番号や相対パスの画像参照を現在のバックエンドURL + キャッシュバスターへ統一
    content = content.replace(
      /!\[([^\]]*)\]\((?:https?:\/\/[^\/]+\/api\/media\/|\/api\/media\/|images\/)?([^)?]+)(?:\?[^)]*)?\)/g,
      (match, alt, filename) => {
        const cleanFilename = filename.split('/').pop();
        const fullUrl = this.getAbsoluteImageUrl(`images/${cleanFilename}`);
        return `![${alt}](${fullUrl})`;
      }
    );

    // 2. 未置換のインデックスプレースホルダー ![image](0) のフォールバック解決
    const images = this.manual.images;
    if (images && images.length > 0) {
      content = content.replace(
        /!\s*\[([^\]]*)\]\s*\(\s*(\d+)\s*\)/g,
        (match, alt, indexStr) => {
          const idx = parseInt(indexStr, 10);
          if (idx < images.length) {
            const img = images[idx];
            const fullUrl = this.getAbsoluteImageUrl(img.image_path);
            return `![${alt || img.description || '静止画'}](${fullUrl})`;
          }
          return match;
        }
      );
    }

    // 3. 改ページ・<br>正規化・コールアウト・太字補正を共通フォーマッタで適用
    return formatMarkdownDecorations(content);
  }

  // 現在の再生位置から静止画を切り出す（insertImmediately=true の場合はカーソル位置へ同時挿入）
  extractCurrentFrame(insertImmediately: boolean = false): void {
    if (!this.videoPlayer || !this.videoPlayer.nativeElement) return;

    const timestamp = this.videoPlayer.nativeElement.currentTime;
    if (timestamp === undefined || timestamp < 0) return;

    this.isExtracting = true;
    const desc = `操作画面 (${timestamp.toFixed(1)}秒)`;

    this.apiService.extractFrame(this.manualId, timestamp, desc).subscribe({
      next: (newImage) => {
        if (!this.manual.images) {
          this.manual.images = [];
        }
        this.manual.images.push(newImage);
        this.isExtracting = false;

        if (insertImmediately) {
          const imgUrl = this.getAbsoluteImageUrl(newImage.image_path);
          const markdownTag = `\n\n![${newImage.description || '静止画'}](${imgUrl})\n\n`;
          this.insertTextAtCursor(markdownTag);
          this.uiService.showToast(`${timestamp.toFixed(1)}秒の静止画を切り出して本文へ挿入しました`, 'success');
        } else {
          this.uiService.showToast(`${timestamp.toFixed(1)}秒の静止画を切り出しました`, 'success', 2500);
        }
      },
      error: (err) => {
        this.uiService.showToast('静止画の切り出しに失敗しました', 'error');
        this.isExtracting = false;
        console.error(err);
      }
    });
  }

  triggerCustomImageUpload(fileInput: HTMLInputElement): void {
    fileInput.click();
  }

  onCustomImageSelected(event: Event, insertImmediately: boolean = false): void {
    const input = event.target as HTMLInputElement;
    if (!input.files || input.files.length === 0) return;

    const files = Array.from(input.files);
    this.importImageFiles(files, insertImmediately, () => {
      input.value = '';
    });
  }

  onImagesDragOver(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isImageDragOver = true;
  }

  onImagesDragLeave(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isImageDragOver = false;
  }

  onImagesDrop(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isImageDragOver = false;

    const dropped = event.dataTransfer?.files;
    if (!dropped || dropped.length === 0) return;

    const imageFiles = Array.from(dropped).filter(f => f.type.startsWith('image/'));
    if (imageFiles.length === 0) {
      this.uiService.showToast('画像ファイル（PNG / JPG / WebP 等）をドロップしてください', 'error');
      return;
    }

    this.importImageFiles(imageFiles, false);
  }

  private importImageFiles(files: File[], insertImmediately: boolean, onFinished?: () => void): void {
    if (!files || files.length === 0) return;
    this.isUploadingCustomImage = true;

    this.apiService.importImages(this.manualId, files).subscribe({
      next: (importedImages) => {
        if (!this.manual.images) {
          this.manual.images = [];
        }
        this.manual.images.push(...importedImages);
        this.isUploadingCustomImage = false;
        if (onFinished) onFinished();

        if (insertImmediately && importedImages.length > 0) {
          const tags = importedImages
            .map(img => `![${img.description || 'インポート画像'}](${this.getAbsoluteImageUrl(img.image_path)})`)
            .join('\n\n');
          this.insertTextAtCursor(`\n\n${tags}\n\n`);
          this.uiService.showToast(`${importedImages.length}件の画像をインポートして本文へ挿入しました`, 'success');
        } else {
          this.uiService.showToast(`${importedImages.length}件の画像をインポートしました`, 'success');
        }
      },
      error: (err) => {
        const msg = err.error?.detail || '画像のインポートに失敗しました';
        this.uiService.showToast(msg, 'error');
        this.isUploadingCustomImage = false;
        if (onFinished) onFinished();
        console.error(err);
      }
    });
  }

  insertTextAtCursor(textToInsert: string): void {
    if (!this.manual) return;
    const currentContent = this.manual.content || '';
    this.isDirty = true;

    if (this.editorTextarea && this.editorTextarea.nativeElement) {
      const textarea = this.editorTextarea.nativeElement;
      const startPos = textarea.selectionStart ?? currentContent.length;
      const endPos = textarea.selectionEnd ?? startPos;

      const savedScrollTop = textarea.scrollTop;
      const savedScrollLeft = textarea.scrollLeft;

      const beforeText = currentContent.substring(0, startPos);
      const afterText = currentContent.substring(endPos);

      this.manual.content = beforeText + textToInsert + afterText;

      setTimeout(() => {
        textarea.focus({ preventScroll: true });
        const newCursorPos = startPos + textToInsert.length;
        textarea.setSelectionRange(newCursorPos, newCursorPos);
        textarea.scrollTop = savedScrollTop;
        textarea.scrollLeft = savedScrollLeft;
      }, 50);
    } else {
      this.manual.content = currentContent + textToInsert;
    }
  }

  insertImageToEditor(img: ManualImage, event: Event): void {
    event.stopPropagation();
    const imgUrl = this.getAbsoluteImageUrl(img.image_path);
    const markdownTag = `\n\n![${img.description || '静止画'}](${imgUrl})\n\n`;
    this.insertTextAtCursor(markdownTag);
    this.uiService.showToast('画像をエディタのカーソル位置に挿入しました', 'info', 2000);
  }

  insertPageBreak(): void {
    const pageBreakTag = `\n\n<!-- pagebreak -->\n\n`;
    this.insertTextAtCursor(pageBreakTag);
    this.uiService.showToast('改ページタグを挿入しました', 'info', 2000);
  }

  deleteImage(img: ManualImage, event: Event): void {
    event.stopPropagation();
    if (confirm('この画像を削除しますか？')) {
      this.apiService.deleteImage(this.manualId, img.id).subscribe({
        next: () => {
          this.manual.images = (this.manual.images || []).filter(i => i.id !== img.id);
          this.uiService.showToast('画像を削除しました', 'info', 2000);
        },
        error: (err) => {
          this.uiService.showToast('画像の削除に失敗しました', 'error');
          console.error(err);
        }
      });
    }
  }

  // ============================================================================
  // Pro Canvas 静止画アノテーションエディタ (v3 Argon Edition)
  // 矩形・丸・矢印に加え、番号スタンプ・テキスト注釈・蛍光ペン・モザイク・Redoに対応
  // ============================================================================
  @ViewChild('editorCanvas') editorCanvas!: ElementRef<HTMLCanvasElement>;
  isImageEditorOpen = false;
  editingImage: ManualImage | null = null;
  selectedTool: CanvasTool = 'rect';
  selectedColor = '#ef4444';
  selectedLineWidth = 4;
  badgeNumber = 1;
  annotationText = 'ここをクリック';
  isSavingEditedImage = false;
  cropSelected = false;
  initialCanvasWidth = 0;
  initialCanvasHeight = 0;

  colorOptions = [
    { name: '赤', value: '#ef4444' },
    { name: '青', value: '#0050cb' },
    { name: 'アンバー', value: '#f59e0b' },
    { name: 'グリーン', value: '#10b981' },
    { name: 'パープル', value: '#7c3aed' },
    { name: '白', value: '#ffffff' },
    { name: '黒', value: '#0f172a' }
  ];

  lineWidthOptions = [
    { label: '細 (2px)', value: 2 },
    { label: '標準 (4px)', value: 4 },
    { label: '太 (8px)', value: 8 },
    { label: '極太 (12px)', value: 12 }
  ];

  private canvasCtx: CanvasRenderingContext2D | null = null;
  private isDrawing = false;
  private startX = 0;
  private startY = 0;
  private currentX = 0;
  private currentY = 0;
  historyStack: ImageData[] = [];
  redoStack: ImageData[] = [];

  openImageEditor(img: ManualImage, event: Event): void {
    event.stopPropagation();
    this.editingImage = img;
    this.isImageEditorOpen = true;
    this.historyStack = [];
    this.redoStack = [];
    this.cropSelected = false;
    this.selectedTool = 'rect';
    this.badgeNumber = 1;

    const fullUrl = this.getAbsoluteImageUrl(img.image_path) + '&t=' + new Date().getTime();
    setTimeout(() => {
      this.initCanvasWithImage(fullUrl);
    }, 100);
  }

  closeImageEditor(): void {
    this.isImageEditorOpen = false;
    this.isImageEditorFullscreen = false;
    this.editingImage = null;
    this.historyStack = [];
    this.redoStack = [];
  }

  initCanvasWithImage(imgUrl: string): void {
    if (!this.editorCanvas) return;
    const canvas = this.editorCanvas.nativeElement;
    this.canvasCtx = canvas.getContext('2d');

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      // 全画面表示時にも鮮明な解像度で細部を編集できるよう、内部キャンバス上限を高精細サイズに設定する
      const maxWidth = 1600;
      const maxHeight = 1200;
      let width = img.width;
      let height = img.height;

      if (width > maxWidth) {
        height = Math.round((height * maxWidth) / width);
        width = maxWidth;
      }
      if (height > maxHeight) {
        width = Math.round((width * maxHeight) / height);
        height = maxHeight;
      }

      canvas.width = width;
      canvas.height = height;
      this.initialCanvasWidth = width;
      this.initialCanvasHeight = height;

      if (this.canvasCtx) {
        this.canvasCtx.drawImage(img, 0, 0, width, height);
        this.saveCanvasState();
      }
    };
    img.src = imgUrl;
  }

  saveCanvasState(): void {
    if (this.canvasCtx && this.editorCanvas) {
      const canvas = this.editorCanvas.nativeElement;
      const imageData = this.canvasCtx.getImageData(0, 0, canvas.width, canvas.height);
      this.historyStack.push(imageData);
      this.redoStack = [];
    }
  }

  undoCanvas(): void {
    if (this.historyStack.length > 1) {
      const current = this.historyStack.pop()!;
      this.redoStack.push(current);
      const prevState = this.historyStack[this.historyStack.length - 1];
      if (this.canvasCtx && this.editorCanvas) {
        const canvas = this.editorCanvas.nativeElement;
        canvas.width = prevState.width;
        canvas.height = prevState.height;
        this.canvasCtx.putImageData(prevState, 0, 0);
      }
      this.cropSelected = false;
    }
  }

  redoCanvas(): void {
    if (this.redoStack.length > 0) {
      const nextState = this.redoStack.pop()!;
      this.historyStack.push(nextState);
      if (this.canvasCtx && this.editorCanvas) {
        const canvas = this.editorCanvas.nativeElement;
        canvas.width = nextState.width;
        canvas.height = nextState.height;
        this.canvasCtx.putImageData(nextState, 0, 0);
      }
      this.cropSelected = false;
    }
  }

  resetCanvas(): void {
    if (this.editingImage) {
      const fullUrl = this.getAbsoluteImageUrl(this.editingImage.image_path) + '&t=' + new Date().getTime();
      this.historyStack = [];
      this.redoStack = [];
      this.cropSelected = false;
      this.badgeNumber = 1;
      this.initCanvasWithImage(fullUrl);
    }
  }

  selectTool(tool: CanvasTool): void {
    if (this.cropSelected || this.selectedTool === 'crop') {
      if (this.historyStack.length > 0 && this.canvasCtx && this.editorCanvas) {
        const lastState = this.historyStack[this.historyStack.length - 1];
        const canvas = this.editorCanvas.nativeElement;
        canvas.width = lastState.width;
        canvas.height = lastState.height;
        this.canvasCtx.putImageData(lastState, 0, 0);
      }
    }
    this.selectedTool = tool;
    this.cropSelected = false;
  }

  onCanvasMouseDown(event: MouseEvent): void {
    if (!this.canvasCtx || !this.editorCanvas) return;
    const rect = this.editorCanvas.nativeElement.getBoundingClientRect();
    const scaleX = this.editorCanvas.nativeElement.width / rect.width;
    const scaleY = this.editorCanvas.nativeElement.height / rect.height;

    this.startX = (event.clientX - rect.left) * scaleX;
    this.startY = (event.clientY - rect.top) * scaleY;
    this.currentX = this.startX;
    this.currentY = this.startY;

    // 番号スタンプやテキストツールはシングルクリックで即座に配置できるようにする
    if (this.selectedTool === 'badge') {
      this.drawBadgeStamp(this.canvasCtx, this.startX, this.startY, this.badgeNumber, this.selectedColor);
      this.badgeNumber++;
      this.saveCanvasState();
      return;
    }

    if (this.selectedTool === 'text') {
      if (!this.annotationText.trim()) return;
      this.drawTextAnnotation(this.canvasCtx, this.startX, this.startY, this.annotationText.trim(), this.selectedColor);
      this.saveCanvasState();
      return;
    }

    this.isDrawing = true;
  }

  onCanvasMouseMove(event: MouseEvent): void {
    if (!this.isDrawing || !this.canvasCtx || !this.editorCanvas) return;
    const rect = this.editorCanvas.nativeElement.getBoundingClientRect();
    const scaleX = this.editorCanvas.nativeElement.width / rect.width;
    const scaleY = this.editorCanvas.nativeElement.height / rect.height;

    this.currentX = (event.clientX - rect.left) * scaleX;
    this.currentY = (event.clientY - rect.top) * scaleY;

    if (this.historyStack.length > 0) {
      this.canvasCtx.putImageData(this.historyStack[this.historyStack.length - 1], 0, 0);
    }

    this.drawPreview(this.canvasCtx, this.startX, this.startY, this.currentX, this.currentY);
  }

  onCanvasMouseUp(event: MouseEvent): void {
    if (!this.isDrawing || !this.canvasCtx || !this.editorCanvas) return;
    this.isDrawing = false;
    const rect = this.editorCanvas.nativeElement.getBoundingClientRect();
    const scaleX = this.editorCanvas.nativeElement.width / rect.width;
    const scaleY = this.editorCanvas.nativeElement.height / rect.height;

    this.currentX = (event.clientX - rect.left) * scaleX;
    this.currentY = (event.clientY - rect.top) * scaleY;

    if (this.selectedTool === 'crop') {
      const cropW = Math.abs(this.currentX - this.startX);
      const cropH = Math.abs(this.currentY - this.startY);
      if (cropW > 10 && cropH > 10) {
        this.cropSelected = true;
      } else {
        this.cropSelected = false;
        if (this.historyStack.length > 0) {
          this.canvasCtx.putImageData(this.historyStack[this.historyStack.length - 1], 0, 0);
        }
      }
    } else {
      this.saveCanvasState();
    }
  }

  private drawPreview(ctx: CanvasRenderingContext2D, x1: number, y1: number, x2: number, y2: number): void {
    if (this.selectedTool === 'crop') {
      ctx.save();
      ctx.setLineDash([6, 6]);
      ctx.strokeStyle = '#0050cb';
      ctx.lineWidth = 2;
      const x = Math.min(x1, x2);
      const y = Math.min(y1, y2);
      const w = Math.abs(x2 - x1);
      const h = Math.abs(y2 - y1);
      ctx.strokeRect(x, y, w, h);
      ctx.restore();
    } else if (this.selectedTool === 'mosaic') {
      this.applyMosaicRegion(ctx, x1, y1, x2, y2);
    } else {
      this.drawShape(ctx, x1, y1, x2, y2, this.selectedTool, this.selectedColor, this.selectedLineWidth);
    }
  }

  private drawShape(ctx: CanvasRenderingContext2D, x1: number, y1: number, x2: number, y2: number, tool: string, color: string, width: number): void {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    const minX = Math.min(x1, x2);
    const minY = Math.min(y1, y2);
    const w = Math.abs(x2 - x1);
    const h = Math.abs(y2 - y1);

    if (tool === 'rect') {
      ctx.strokeRect(minX, minY, w, h);
    } else if (tool === 'circle') {
      ctx.beginPath();
      ctx.ellipse(minX + w / 2, minY + h / 2, w / 2, h / 2, 0, 0, Math.PI * 2);
      ctx.stroke();
    } else if (tool === 'highlight') {
      ctx.globalAlpha = 0.32;
      ctx.fillRect(minX, minY, w, Math.max(h, 16));
    } else if (tool === 'arrow') {
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();

      const headLength = Math.max(14, width * 3.2);
      const angle = Math.atan2(y2 - y1, x2 - x1);

      ctx.beginPath();
      ctx.moveTo(x2, y2);
      ctx.lineTo(x2 - headLength * Math.cos(angle - Math.PI / 6), y2 - headLength * Math.sin(angle - Math.PI / 6));
      ctx.lineTo(x2 - headLength * Math.cos(angle + Math.PI / 6), y2 - headLength * Math.sin(angle + Math.PI / 6));
      ctx.closePath();
      ctx.fill();
    }

    ctx.restore();
  }

  // 番号スタンプの描画（手順番号と画像内の操作箇所を視覚的に一致させるため）
  private drawBadgeStamp(ctx: CanvasRenderingContext2D, x: number, y: number, num: number, color: string): void {
    const radius = 16;
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();

    ctx.fillStyle = color === '#ffffff' ? '#0f172a' : '#ffffff';
    ctx.font = 'bold 15px Inter, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(String(num), x, y + 1);
    ctx.restore();
  }

  // テキスト注釈の描画（背景ラベル付きでどんな背景画像上でも高い視認性を保つため）
  private drawTextAnnotation(ctx: CanvasRenderingContext2D, x: number, y: number, text: string, color: string): void {
    ctx.save();
    ctx.font = 'bold 15px "Noto Sans JP", Inter, sans-serif';
    const metrics = ctx.measureText(text);
    const padX = 10;
    const padY = 6;
    const boxW = metrics.width + padX * 2;
    const boxH = 28;

    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.roundRect(x, y - boxH / 2, boxW, boxH, 6);
    ctx.fill();

    ctx.lineWidth = 2;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();

    ctx.fillStyle = color === '#ffffff' ? '#0f172a' : '#ffffff';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, x + padX, y + 1);
    ctx.restore();
  }

  // ドラッグ領域のピクセルモザイク処理（画面内の機密情報や個人名を安全に秘匿するため）
  private applyMosaicRegion(ctx: CanvasRenderingContext2D, x1: number, y1: number, x2: number, y2: number): void {
    const minX = Math.max(0, Math.floor(Math.min(x1, x2)));
    const minY = Math.max(0, Math.floor(Math.min(y1, y2)));
    const w = Math.floor(Math.abs(x2 - x1));
    const h = Math.floor(Math.abs(y2 - y1));
    if (w < 4 || h < 4) return;

    const blockSize = 10;
    const imgData = ctx.getImageData(minX, minY, w, h);
    const data = imgData.data;

    for (let py = 0; py < h; py += blockSize) {
      for (let px = 0; px < w; px += blockSize) {
        const sampleIdx = (py * w + px) * 4;
        const r = data[sampleIdx];
        const g = data[sampleIdx + 1];
        const b = data[sampleIdx + 2];

        for (let by = 0; by < blockSize && py + by < h; by++) {
          for (let bx = 0; bx < blockSize && px + bx < w; bx++) {
            const idx = ((py + by) * w + (px + bx)) * 4;
            data[idx] = r;
            data[idx + 1] = g;
            data[idx + 2] = b;
          }
        }
      }
    }
    ctx.putImageData(imgData, minX, minY);
  }

  applyCrop(): void {
    if (!this.canvasCtx || !this.editorCanvas || !this.cropSelected) return;
    const canvas = this.editorCanvas.nativeElement;
    const x = Math.min(this.startX, this.currentX);
    const y = Math.min(this.startY, this.currentY);
    const w = Math.abs(this.currentX - this.startX);
    const h = Math.abs(this.currentY - this.startY);

    if (w < 10 || h < 10) return;

    if (this.historyStack.length > 0) {
      const lastState = this.historyStack[this.historyStack.length - 1];
      this.canvasCtx.putImageData(lastState, 0, 0);
    }

    const croppedData = this.canvasCtx.getImageData(x, y, w, h);
    canvas.width = w;
    canvas.height = h;

    this.canvasCtx.putImageData(croppedData, 0, 0);
    this.cropSelected = false;
    this.saveCanvasState();
  }

  resizeImage(scalePercent: number): void {
    if (!this.canvasCtx || !this.editorCanvas) return;
    const canvas = this.editorCanvas.nativeElement;

    let newWidth: number;
    let newHeight: number;

    if (scalePercent === 100) {
      newWidth = this.initialCanvasWidth || canvas.width;
      newHeight = this.initialCanvasHeight || canvas.height;
    } else {
      newWidth = Math.round(canvas.width * (scalePercent / 100));
      newHeight = Math.round(canvas.height * (scalePercent / 100));
    }

    if (newWidth < 40 || newHeight < 40) return;

    const tempCanvas = document.createElement('canvas');
    tempCanvas.width = canvas.width;
    tempCanvas.height = canvas.height;
    const tempCtx = tempCanvas.getContext('2d');
    if (!tempCtx) return;
    tempCtx.putImageData(this.canvasCtx.getImageData(0, 0, canvas.width, canvas.height), 0, 0);

    canvas.width = newWidth;
    canvas.height = newHeight;

    this.canvasCtx.imageSmoothingEnabled = true;
    this.canvasCtx.imageSmoothingQuality = 'high';
    this.canvasCtx.drawImage(tempCanvas, 0, 0, tempCanvas.width, tempCanvas.height, 0, 0, newWidth, newHeight);

    this.cropSelected = false;
    this.saveCanvasState();
  }

  saveEditedImage(): void {
    if (!this.editorCanvas || !this.editingImage || !this.canvasCtx) return;
    this.isSavingEditedImage = true;

    if (this.cropSelected && this.historyStack.length > 0) {
      const lastState = this.historyStack[this.historyStack.length - 1];
      this.canvasCtx.putImageData(lastState, 0, 0);
      this.cropSelected = false;
    }

    const canvas = this.editorCanvas.nativeElement;

    canvas.toBlob((blob) => {
      if (!blob || !this.editingImage) {
        this.isSavingEditedImage = false;
        this.uiService.showToast('画像データの生成に失敗しました', 'error');
        return;
      }

      this.apiService.updateImage(this.manualId, this.editingImage.id, blob).subscribe({
        next: (updatedImage) => {
          this.isSavingEditedImage = false;
          this.closeImageEditor();

          this.imageCacheBuster = Date.now();

          if (this.manual.images) {
            const idx = this.manual.images.findIndex(i => i.id === updatedImage.id);
            if (idx !== -1) {
              this.manual.images[idx] = updatedImage;
            }
          }

          if (this.manual.content) {
            const filename = updatedImage.image_path.substring(updatedImage.image_path.lastIndexOf('/') + 1);
            const regex = new RegExp(`(${filename})(\\?v=\\d+)?`, 'g');
            this.manual.content = this.manual.content.replace(regex, `$1?v=${this.imageCacheBuster}`);
          }

          this.uiService.showToast('編集した画像を保存・反映しました', 'success');
        },
        error: (err) => {
          this.isSavingEditedImage = false;
          this.uiService.showToast('画像の保存に失敗しました', 'error');
          console.error(err);
        }
      });
    }, 'image/png');
  }
}
