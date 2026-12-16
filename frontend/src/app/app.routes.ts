import { Routes } from '@angular/router';
import { DashboardComponent } from './components/dashboard/dashboard.component';
import { ManualCreatorComponent } from './components/manual-creator/manual-creator.component';
import { ManualEditorComponent } from './components/manual-editor/manual-editor.component';
import { SettingsComponent } from './components/settings/settings.component';
import { MarkdownHelpComponent } from './components/markdown-help/markdown-help.component';

export const routes: Routes = [
  { path: '', component: DashboardComponent },
  { path: 'create', component: ManualCreatorComponent },
  { path: 'edit/:id', component: ManualEditorComponent },
  { path: 'settings', component: SettingsComponent },
  { path: 'help', component: MarkdownHelpComponent },
  { path: '**', redirectTo: '' }
];

