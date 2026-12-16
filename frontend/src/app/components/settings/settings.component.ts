import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule } from '@angular/router';
import {
  ApiService,
  ApiKeysStatus,
  ApiKeyItem,
  AiModel,
  Manual
} from '../../services/api.service';
import { UiService } from '../../services/ui.service';
import {
  LucideAngularModule,
  ArrowLeft,
  Settings,
  Key,
  Sparkles,
  RefreshCw,
  Eye,
  EyeOff,
  CheckCircle2,
  AlertCircle,
  Trash2,
  ShieldCheck,
  Plus,
  Check,
  Tag,
  Search,
  Save,
  LayoutDashboard,
  FileText,
  Sun,
  Moon,
  ChevronLeft,
  ChevronRight,
  Download,
  Sliders,
  HelpCircle,
  X
} from 'lucide-angular';

export type SettingsCategory = 'all' | 'api-keys' | 'ai-models';

@Component({
  selector: 'app-settings',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule, LucideAngularModule],
  templateUrl: './settings.component.html',
  styleUrls: ['./settings.component.css']
})
export class SettingsComponent implements OnInit {
  /**
   * 今後設定項目が追加された際にも拡張しやすいよう、カテゴリタブによる表示切り替え構造を採用する。
   */
  activeCategory: SettingsCategory = 'all';

  recentManuals: Manual[] = [];

  // --- APIキー管理用状態 ---
  keyLabelInput = '';
  apiKeyInput = '';
  showPassword = false;
  isLoadingKeys = false;
  isSavingKey = false;
  isOperatingKeyId: string | null = null;
  keyErrorMessage = '';
  keySuccessMessage = '';

  keysStatus: ApiKeysStatus = {
    active_id: null,
    active_label: null,
    keys: [],
    using_fallback: false,
    fallback_masked_key: null
  };

  // --- AIモデル更新・使用モデル設定用状態 ---
  downloadedModels: AiModel[] = [];
  selectedModelIds = new Set<string>();
  savedModelIds = new Set<string>();
  modelSearchQuery = '';
  showRecommendedOnly = false;
  isLoadingModels = false;
  isSyncingModels = false;
  isSavingModels = false;
  modelErrorMessage = '';
  modelSuccessMessage = '';

  // Icons
  ArrowLeftIcon = ArrowLeft;
  SettingsIcon = Settings;
  KeyIcon = Key;
  SparklesIcon = Sparkles;
  RefreshIcon = RefreshCw;
  EyeIcon = Eye;
  EyeOffIcon = EyeOff;
  CheckCircleIcon = CheckCircle2;
  AlertIcon = AlertCircle;
  TrashIcon = Trash2;
  ShieldIcon = ShieldCheck;
  PlusIcon = Plus;
  CheckIcon = Check;
  TagIcon = Tag;
  SearchIcon = Search;
  SaveIcon = Save;
  DashboardIcon = LayoutDashboard;
  FileTextIcon = FileText;
  SunIcon = Sun;
  MoonIcon = Moon;
  ChevronLeftIcon = ChevronLeft;
  ChevronRightIcon = ChevronRight;
  DownloadIcon = Download;
  SlidersIcon = Sliders;
  HelpCircleIcon = HelpCircle;
  ClearIcon = X;

  constructor(
    private apiService: ApiService,
    public uiService: UiService
  ) {}

  ngOnInit(): void {
    this.loadRecentManuals();
    this.loadKeyStatus();
    this.loadSettingsModels();
  }

  loadRecentManuals(): void {
    this.apiService.getManuals().subscribe({
      next: (data) => {
        this.recentManuals = (data || []).slice(0, 5);
      },
      error: () => {}
    });
  }

  // ===========================================================================
  // APIキー管理ロジック
  // ===========================================================================
  loadKeyStatus(): void {
    this.isLoadingKeys = true;
    this.keyErrorMessage = '';
    this.apiService.getApiKeysStatus().subscribe({
      next: (res) => {
        this.keysStatus = res;
        this.isLoadingKeys = false;
      },
      error: (err) => {
        console.error(err);
        this.isLoadingKeys = false;
        this.keyErrorMessage = 'APIキーステータスの取得に失敗しました。';
      }
    });
  }

  get activeKeyDisplayLabel(): string {
    if (this.keysStatus.active_label) {
      return this.keysStatus.active_label;
    }
    if (this.keysStatus.keys && this.keysStatus.keys.length > 0) {
      return this.keysStatus.keys[0].label;
    }
    if (this.keysStatus.using_fallback) {
      return 'システム標準';
    }
    return '未設定';
  }

  togglePasswordVisibility(): void {
    this.showPassword = !this.showPassword;
  }

  addKey(): void {
    if (!this.apiKeyInput.trim()) {
      this.keyErrorMessage = 'APIキーを入力してください。';
      return;
    }

    const label = this.keyLabelInput.trim() || `キー #${this.keysStatus.keys.length + 1}`;
    this.isSavingKey = true;
    this.keyErrorMessage = '';
    this.keySuccessMessage = '';

    this.apiService.addApiKey(label, this.apiKeyInput.trim()).subscribe({
      next: () => {
        this.isSavingKey = false;
        this.apiKeyInput = '';
        this.keyLabelInput = '';
        this.keySuccessMessage = `APIキー「${label}」を登録し、有効化しました。`;
        this.uiService.showToast(`APIキー「${label}」を追加しました`, 'success');
        this.loadKeyStatus();
      },
      error: (err) => {
        this.isSavingKey = false;
        const apiDetail = err.error?.detail;
        this.keyErrorMessage = (apiDetail && typeof apiDetail === 'string')
          ? apiDetail
          : 'APIキーの登録に失敗しました。入力内容をご確認ください。';
      }
    });
  }

  setActiveKey(keyItem: ApiKeyItem): void {
    if (keyItem.is_active) return;

    this.isOperatingKeyId = keyItem.id;
    this.keyErrorMessage = '';
    this.keySuccessMessage = '';

    this.apiService.setActiveApiKey(keyItem.id).subscribe({
      next: () => {
        this.isOperatingKeyId = null;
        this.keySuccessMessage = `使用するAPIキーを「${keyItem.label}」に切り替えました。`;
        this.uiService.showToast(`「${keyItem.label}」に切り替えました`, 'info');
        this.loadKeyStatus();
      },
      error: () => {
        this.isOperatingKeyId = null;
        this.keyErrorMessage = 'APIキーの切り替えに失敗しました。';
      }
    });
  }

  deleteKeyItem(keyItem: ApiKeyItem, event: Event): void {
    event.stopPropagation();
    if (!confirm(`APIキー「${keyItem.label}」を削除しますか？`)) {
      return;
    }

    this.isOperatingKeyId = keyItem.id;
    this.keyErrorMessage = '';
    this.keySuccessMessage = '';

    this.apiService.deleteApiKeyItem(keyItem.id).subscribe({
      next: () => {
        this.isOperatingKeyId = null;
        this.keySuccessMessage = `APIキー「${keyItem.label}」を削除しました。`;
        this.uiService.showToast(`APIキー「${keyItem.label}」を削除しました`, 'info');
        this.loadKeyStatus();
      },
      error: () => {
        this.isOperatingKeyId = null;
        this.keyErrorMessage = 'APIキーの削除に失敗しました。';
      }
    });
  }

  // ===========================================================================
  // AIモデル更新 & 使用するAIモデル設定ロジック
  // ===========================================================================
  loadSettingsModels(): void {
    this.isLoadingModels = true;
    this.modelErrorMessage = '';
    this.apiService.getSettingsModels().subscribe({
      next: (models) => {
        this.applyModelsList(models || []);
        this.isLoadingModels = false;
      },
      error: (err) => {
        console.error(err);
        this.isLoadingModels = false;
        this.modelErrorMessage = 'AIモデル設定の読み込みに失敗しました。';
      }
    });
  }

  syncModelsFromGemini(): void {
    this.isSyncingModels = true;
    this.modelErrorMessage = '';
    this.modelSuccessMessage = '';

    this.apiService.syncSettingsModels().subscribe({
      next: (models) => {
        this.isSyncingModels = false;
        const list = models || [];
        this.applyModelsList(list);
        this.modelSuccessMessage = `Gemini APIから利用可能なモデル一覧（${list.length}件）をダウンロードしました。使用するモデルにチェックを入れて保存してください。`;
        this.uiService.showToast(`AIモデル一覧（${list.length}件）を更新しました`, 'success');
      },
      error: (err) => {
        this.isSyncingModels = false;
        const apiDetail = err.error?.detail;
        this.modelErrorMessage = (apiDetail && typeof apiDetail === 'string')
          ? apiDetail
          : 'AIモデル一覧のダウンロードに失敗しました。APIキー設定や通信状況をご確認ください。';
        this.uiService.showToast('AIモデル一覧のダウンロードに失敗しました', 'error');
      }
    });
  }

  private applyModelsList(models: AiModel[]): void {
    this.downloadedModels = models;
    const enabledIds = models.filter(m => m.is_enabled).map(m => m.id);
    this.selectedModelIds = new Set<string>(enabledIds);
    this.savedModelIds = new Set<string>(enabledIds);
  }

  get filteredModels(): AiModel[] {
    const q = this.modelSearchQuery.trim().toLowerCase();
    return this.downloadedModels.filter(m => {
      if (this.showRecommendedOnly && !m.is_recommended) {
        return false;
      }
      if (!q) return true;
      return (
        (m.name || '').toLowerCase().includes(q) ||
        (m.id || '').toLowerCase().includes(q) ||
        (m.description || '').toLowerCase().includes(q) ||
        (m.recommendation_badge || '').toLowerCase().includes(q) ||
        (m.credit_cost_label || '').toLowerCase().includes(q)
      );
    });
  }

  get recommendedModelsCount(): number {
    return this.downloadedModels.filter(m => m.is_recommended).length;
  }

  selectRecommendedModels(): void {
    this.selectedModelIds.clear();
    for (const m of this.downloadedModels) {
      if (m.is_recommended) {
        this.selectedModelIds.add(m.id);
      }
    }
  }

  get lastSyncedAt(): string | null {
    if (!this.downloadedModels || this.downloadedModels.length === 0) return null;
    for (const m of this.downloadedModels) {
      if (m.updated_at) return m.updated_at;
    }
    return null;
  }

  get hasUnsavedModelChanges(): boolean {
    if (this.selectedModelIds.size !== this.savedModelIds.size) return true;
    for (const id of this.selectedModelIds) {
      if (!this.savedModelIds.has(id)) return true;
    }
    return false;
  }

  isModelSelected(modelId: string): boolean {
    return this.selectedModelIds.has(modelId);
  }

  toggleModelSelection(modelId: string): void {
    if (this.selectedModelIds.has(modelId)) {
      this.selectedModelIds.delete(modelId);
    } else {
      this.selectedModelIds.add(modelId);
    }
  }

  selectAllModels(): void {
    for (const m of this.filteredModels) {
      this.selectedModelIds.add(m.id);
    }
  }

  deselectAllModels(): void {
    for (const m of this.filteredModels) {
      this.selectedModelIds.delete(m.id);
    }
  }

  saveModelSelection(): void {
    this.isSavingModels = true;
    this.modelErrorMessage = '';
    this.modelSuccessMessage = '';

    const enabledList = Array.from(this.selectedModelIds);
    this.apiService.updateEnabledModels(enabledList).subscribe({
      next: (updatedModels) => {
        this.isSavingModels = false;
        this.applyModelsList(updatedModels || []);
        this.modelSuccessMessage = `使用するAIモデルの設定（${this.savedModelIds.size}件）を保存しました。`;
        this.uiService.showToast(`使用するAIモデル（${this.savedModelIds.size}件）を保存しました`, 'success');
      },
      error: (err) => {
        this.isSavingModels = false;
        const apiDetail = err.error?.detail;
        this.modelErrorMessage = (apiDetail && typeof apiDetail === 'string')
          ? apiDetail
          : 'AIモデル設定の保存に失敗しました。';
        this.uiService.showToast('AIモデル設定の保存に失敗しました', 'error');
      }
    });
  }
}
