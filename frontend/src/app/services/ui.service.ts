import { Injectable } from '@angular/core';
import { BehaviorSubject } from 'rxjs';

export type ToastType = 'success' | 'error' | 'info' | 'warning';

export interface ToastMessage {
  id: string;
  message: string;
  type: ToastType;
}

@Injectable({
  providedIn: 'root'
})
export class UiService {
  /**
   * 画面全体のテーマ（ライト/ダーク）、サイドバーの開閉状態、および非ブロッキングなトースト通知を
   * アプリケーション全体で一元管理し、コンポーネント間の重複実装を排除するため。
   */
  private readonly THEME_KEY = 'manual_ai_v3_theme';
  private readonly SIDEBAR_KEY = 'manual_ai_v3_sidebar_collapsed';

  private darkModeSubject = new BehaviorSubject<boolean>(false);
  isDarkMode$ = this.darkModeSubject.asObservable();

  private sidebarCollapsedSubject = new BehaviorSubject<boolean>(false);
  isSidebarCollapsed$ = this.sidebarCollapsedSubject.asObservable();

  private toastsSubject = new BehaviorSubject<ToastMessage[]>([]);
  toasts$ = this.toastsSubject.asObservable();

  constructor() {
    this.initPreferences();
  }

  private initPreferences(): void {
    if (typeof window === 'undefined') return;

    const savedTheme = localStorage.getItem(this.THEME_KEY);
    const isDark = savedTheme === 'dark';
    this.applyTheme(isDark);

    const savedSidebar = localStorage.getItem(this.SIDEBAR_KEY);
    if (savedSidebar === 'true') {
      this.sidebarCollapsedSubject.next(true);
    }
  }

  get isDarkMode(): boolean {
    return this.darkModeSubject.value;
  }

  get isSidebarCollapsed(): boolean {
    return this.sidebarCollapsedSubject.value;
  }

  toggleTheme(): void {
    this.applyTheme(!this.darkModeSubject.value);
  }

  private applyTheme(isDark: boolean): void {
    this.darkModeSubject.next(isDark);
    if (typeof document !== 'undefined') {
      document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
    }
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(this.THEME_KEY, isDark ? 'dark' : 'light');
    }
  }

  toggleSidebar(): void {
    const nextState = !this.sidebarCollapsedSubject.value;
    this.sidebarCollapsedSubject.next(nextState);
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(this.SIDEBAR_KEY, String(nextState));
    }
  }

  showToast(message: string, type: ToastType = 'info', durationMs: number = 3800): void {
    const id = `toast_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`;
    const newToast: ToastMessage = { id, message, type };
    const current = this.toastsSubject.value;
    this.toastsSubject.next([...current, newToast]);

    setTimeout(() => {
      this.dismissToast(id);
    }, durationMs);
  }

  dismissToast(id: string): void {
    const filtered = this.toastsSubject.value.filter(t => t.id !== id);
    this.toastsSubject.next(filtered);
  }
}
