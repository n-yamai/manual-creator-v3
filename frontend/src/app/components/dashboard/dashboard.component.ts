import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule, Router } from '@angular/router';
import { ApiService, Manual, DashboardStats, AiModel } from '../../services/api.service';
import { UiService } from '../../services/ui.service';
import { BackupModalComponent } from '../backup-modal/backup-modal.component';
import {
  LucideAngularModule,
  Plus,
  FileText,
  Trash2,
  Edit3,
  Download,
  Calendar,
  Clock,
  Video,
  LayoutDashboard,
  Search,
  Sparkles,
  BookOpen,
  Key,
  Settings,
  Database,
  Star,
  Copy,
  LayoutGrid,
  List,
  Sun,
  Moon,
  ChevronLeft,
  ChevronRight,
  Image as ImageIcon,
  Layers,
  Tag,
  X,
  Filter,
  Upload
} from 'lucide-angular';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    RouterModule,
    LucideAngularModule,
    BackupModalComponent
  ],
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.css']
})
export class DashboardComponent implements OnInit {
  manuals: Manual[] = [];
  filteredManuals: Manual[] = [];
  recentManuals: Manual[] = [];
  favoriteManuals: Manual[] = [];
  stats: DashboardStats | null = null;

  // 検索・フィルタ・ソート・表示モード状態
  searchQuery = '';
  selectedCategory = 'ALL';
  selectedStatus = 'ALL';
  sortBy: 'updated_desc' | 'created_desc' | 'title_asc' | 'steps_desc' = 'updated_desc';
  viewMode: 'grid' | 'list' = 'grid';

  defaultCategories = [
    '業務手順',
    'システム操作',
    'オンボーディング',
    'トラブルシューティング',
    'セキュリティ・管理'
  ];

  loading = true;
  error = '';
  isBackupModalOpen = false;
  activeKeyLabel: string | null = null;
  enabledModels: AiModel[] = [];
  duplicatingId: number | null = null;
  isImportingHtml = false;

  // Icons
  PlusIcon = Plus;
  FileTextIcon = FileText;
  TrashIcon = Trash2;
  EditIcon = Edit3;
  DownloadIcon = Download;
  CalendarIcon = Calendar;
  ClockIcon = Clock;
  VideoIcon = Video;
  DashboardIcon = LayoutDashboard;
  SearchIcon = Search;
  SparklesIcon = Sparkles;
  BookOpenIcon = BookOpen;
  KeyIcon = Key;
  SettingsIcon = Settings;
  DatabaseIcon = Database;
  StarIcon = Star;
  CopyIcon = Copy;
  GridIcon = LayoutGrid;
  ListIcon = List;
  SunIcon = Sun;
  MoonIcon = Moon;
  ChevronLeftIcon = ChevronLeft;
  ChevronRightIcon = ChevronRight;
  ImageIcon = ImageIcon;
  LayersIcon = Layers;
  TagIcon = Tag;
  ClearIcon = X;
  FilterIcon = Filter;
  UploadIcon = Upload;

  constructor(
    private apiService: ApiService,
    public uiService: UiService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.loadManuals();
    this.loadStats();
    this.loadKeyStatus();
    this.loadEnabledModels();
  }

  loadEnabledModels(): void {
    this.apiService.getModels().subscribe({
      next: (models) => {
        this.enabledModels = models || [];
      },
      error: () => {}
    });
  }

  get aiEngineSummary(): string {
    if (!this.enabledModels || this.enabledModels.length === 0) {
      return 'AIモデル未設定（設定画面から取得）';
    }
    const first = this.enabledModels[0].name || this.enabledModels[0].id;
    return this.enabledModels.length > 1
      ? `${first} ほか (${this.enabledModels.length}件)`
      : first;
  }

  loadKeyStatus(): void {
    this.apiService.getApiKeysStatus().subscribe({
      next: (res) => {
        this.activeKeyLabel = res.active_label || (res.keys && res.keys.length > 0 ? res.keys[0].label : (res.using_fallback ? 'システム標準' : null));
      },
      error: () => {}
    });
  }

  loadStats(): void {
    this.apiService.getDashboardStats().subscribe({
      next: (st) => {
        this.stats = st;
      },
      error: () => {}
    });
  }

  loadManuals(): void {
    this.loading = true;
    this.error = '';
    this.apiService.getManuals().subscribe({
      next: (data) => {
        this.manuals = data;
        this.recentManuals = data.slice(0, 5);
        this.favoriteManuals = data.filter(m => m.is_favorite);
        this.applyFilters();
        this.loading = false;
      },
      error: (err) => {
        this.error = '手順書の読み込みに失敗しました。バックエンドサーバーが起動しているか確認してください。';
        this.loading = false;
        console.error(err);
      }
    });
  }

  onBackupRestored(): void {
    this.loadManuals();
    this.loadStats();
    this.uiService.showToast('バックアップからの復元が完了し、一覧を更新しました。', 'success');
  }

  get availableCategories(): string[] {
    const set = new Set<string>(this.defaultCategories);
    for (const m of this.manuals) {
      if (m.category && m.category.trim()) {
        set.add(m.category.trim());
      }
    }
    return Array.from(set);
  }

  selectCategoryFilter(cat: string): void {
    this.selectedCategory = cat;
    this.applyFilters();
  }

  filterByTag(tag: string, event: Event): void {
    event.stopPropagation();
    this.searchQuery = tag;
    this.applyFilters();
  }

  clearSearch(): void {
    this.searchQuery = '';
    this.applyFilters();
  }

  applyFilters(): void {
    const q = this.searchQuery.trim().toLowerCase();

    let result = this.manuals.filter(m => {
      // カテゴリ / お気に入りフィルタ
      if (this.selectedCategory === 'FAVORITES') {
        if (!m.is_favorite) return false;
      } else if (this.selectedCategory !== 'ALL') {
        if ((m.category || '業務手順') !== this.selectedCategory) return false;
      }

      // ステータスフィルタ
      if (this.selectedStatus !== 'ALL') {
        if ((m.status || 'published') !== this.selectedStatus) return false;
      }

      // キーワード検索（タイトル・本文・タグ・カテゴリ）
      if (q) {
        const inTitle = (m.title || '').toLowerCase().includes(q);
        const inContent = (m.content || '').toLowerCase().includes(q);
        const inTags = (m.tags || '').toLowerCase().includes(q);
        const inCategory = (m.category || '').toLowerCase().includes(q);
        if (!inTitle && !inContent && !inTags && !inCategory) {
          return false;
        }
      }

      return true;
    });

    // ソート適用
    result = [...result].sort((a, b) => {
      if (this.sortBy === 'title_asc') {
        return (a.title || '').localeCompare(b.title || '', 'ja');
      }
      if (this.sortBy === 'steps_desc') {
        return (b.step_count || 0) - (a.step_count || 0);
      }
      if (this.sortBy === 'created_desc') {
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      }
      // デフォルト: updated_desc (ピン留めを優先しつつ更新日時降順)
      if (a.is_favorite && !b.is_favorite) return -1;
      if (!a.is_favorite && b.is_favorite) return 1;
      return new Date(b.updated_at || b.created_at).getTime() - new Date(a.updated_at || a.created_at).getTime();
    });

    this.filteredManuals = result;
  }

  toggleFavorite(manual: Manual, event: Event): void {
    event.stopPropagation();
    this.apiService.toggleFavorite(manual.id).subscribe({
      next: (updated) => {
        manual.is_favorite = updated.is_favorite;
        this.favoriteManuals = this.manuals.filter(m => m.is_favorite);
        this.loadStats();
        this.applyFilters();
        this.uiService.showToast(
          updated.is_favorite ? `「${manual.title}」をお気に入りに追加しました` : `お気に入りを解除しました`,
          'info',
          2500
        );
      },
      error: () => {
        this.uiService.showToast('お気に入りの更新に失敗しました。', 'error');
      }
    });
  }

  duplicateManual(manual: Manual, event: Event): void {
    event.stopPropagation();
    if (this.duplicatingId === manual.id) return;
    this.duplicatingId = manual.id;

    this.apiService.duplicateManual(manual.id).subscribe({
      next: (cloned) => {
        this.duplicatingId = null;
        this.uiService.showToast(`「${cloned.title}」を複製しました！`, 'success');
        this.loadManuals();
        this.loadStats();
      },
      error: () => {
        this.duplicatingId = null;
        this.uiService.showToast('手順書の複製に失敗しました。', 'error');
      }
    });
  }

  deleteManual(id: number, event: Event): void {
    event.stopPropagation();
    if (confirm('本当にこの手順書を削除しますか？関連する切り出し画像も削除されます。')) {
      this.apiService.deleteManual(id).subscribe({
        next: () => {
          this.uiService.showToast('手順書を削除しました。', 'info');
          this.loadManuals();
          this.loadStats();
        },
        error: (err) => {
          this.uiService.showToast('削除に失敗しました。', 'error');
          console.error(err);
        }
      });
    }
  }

  downloadPdf(id: number, event: Event): void {
    event.stopPropagation();
    window.open(this.apiService.getPdfUrl(id), '_blank');
  }

  navigateToEditor(id: number): void {
    this.router.navigate(['/edit', id]);
  }

  triggerHtmlImport(fileInput: HTMLInputElement): void {
    fileInput.click();
  }

  onHtmlFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (!input.files || input.files.length === 0) return;

    const file = input.files[0];
    this.isImportingHtml = true;

    this.apiService.importHtmlManual(file).subscribe({
      next: (createdManual) => {
        this.isImportingHtml = false;
        input.value = '';
        this.uiService.showToast(`HTML手順書「${createdManual.title}」を読み込みました`, 'success');
        this.router.navigate(['/edit', createdManual.id]);
      },
      error: (err) => {
        this.isImportingHtml = false;
        input.value = '';
        const detail = err.error?.detail;
        this.uiService.showToast(
          typeof detail === 'string' ? detail : 'HTML手順書の読み込みに失敗しました',
          'error',
          4500
        );
        console.error(err);
      }
    });
  }

  getThumbnailUrl(manual: Manual): string | null {
    if (!manual.thumbnail_path) return null;
    return this.apiService.getMediaUrl(manual.thumbnail_path);
  }

  getCleanSnippet(content: string | null | undefined): string {
    if (!content) return '本文がまだ記述されていません。';
    const cleaned = content
      .replace(/!\[[^\]]*\]\([^)]+\)/g, '') // 画像記法を除去
      .replace(/<!--\s*pagebreak\s*-->|\[pagebreak\]/gi, '') // 改ページタグを除去
      .replace(/\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]/gi, '') // コールアウト識別子を除去
      .replace(/^#{1,6}\s+/gm, '') // 見出し記号を除去
      .replace(/[*_~`>-]/g, '') // 装飾記号を除去
      .replace(/\s+/g, ' ')
      .trim();
    return cleaned.length > 95 ? cleaned.substring(0, 95) + '...' : (cleaned || '画像中心の手順書です。');
  }

  getTagsList(tags: string | undefined): string[] {
    if (!tags) return [];
    return tags.split(',').map(t => t.trim()).filter(t => !!t).slice(0, 4);
  }

  getStatusLabel(status: string | undefined): string {
    switch (status) {
      case 'draft': return '下書き';
      case 'review': return 'レビュー中';
      default: return '公開中';
    }
  }
}
