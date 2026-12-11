import { createRouter, createWebHistory } from 'vue-router'
import WelcomeView from './views/WelcomeView.vue'
import IncidentsView from './views/IncidentsView.vue'
import IncidentDetailView from './views/IncidentDetailView.vue'
import CurrentStateView from './views/CurrentStateView.vue'
import AnalysesView from './views/AnalysesView.vue'
import AnalysisDetailView from './views/AnalysisDetailView.vue'
import SettingsView from './views/SettingsView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'welcome', component: WelcomeView },
    { path: '/incidents', name: 'incidents', component: IncidentsView },
    { path: '/incidents/:id', name: 'incident', component: IncidentDetailView, props: true },
    { path: '/analyze', redirect: { name: 'current-state' } },
    { path: '/analyze/current-state', name: 'current-state', component: CurrentStateView },
    { path: '/analyses', name: 'analyses', component: AnalysesView },
    { path: '/analyses/:id', name: 'analysis', component: AnalysisDetailView, props: true },
    { path: '/settings', name: 'settings', component: SettingsView },
    { path: '/:path(.*)', redirect: '/' },
  ],
})
