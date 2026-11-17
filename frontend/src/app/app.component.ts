import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterOutlet } from '@angular/router';
import { UiService, ToastMessage } from './services/ui.service';
import {
  LucideAngularModule,
  CheckCircle2,
  AlertCircle,
  Info,
  AlertTriangle,
  X
} from 'lucide-angular';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, RouterOutlet, LucideAngularModule],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css'
})
export class AppComponent {
  title = 'ManualAI v3 — Argon Edition';

  CheckIcon = CheckCircle2;
  ErrorIcon = AlertCircle;
  InfoIcon = Info;
  WarnIcon = AlertTriangle;
  CloseIcon = X;

  constructor(public uiService: UiService) {}

  dismissToast(id: string): void {
    this.uiService.dismissToast(id);
  }
}
