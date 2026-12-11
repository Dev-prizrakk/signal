import { createRouter, createWebHistory } from 'vue-router'
import WelcomeView from './views/WelcomeView.vue'
import IncidentsView from './views/IncidentsView.vue'
import IncidentDetailView from './views/IncidentDetailView.vue'
import CamerasView from './views/CamerasView.vue'
import CameraDetailView from './views/CameraDetailView.vue'
import AnalyzeView from './views/AnalyzeView.vue'
import LightsView from './views/LightsView.vue'
import LightDetailView from './views/LightDetailView.vue'
import AnalysesView from './views/AnalysesView.vue'
import AnalysisDetailView from './views/AnalysisDetailView.vue'
import SettingsView from './views/SettingsView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'welcome', component: WelcomeView },
    { path: '/incidents', name: 'incidents', component: IncidentsView },
    { path: '/incidents/:id', name: 'incident', component: IncidentDetailView, props: true },
    { path: '/cameras', name: 'cameras', component: CamerasView },
    { path: '/cameras/:id', name: 'camera', component: CameraDetailView, props: true },
    { path: '/analyze', name: 'analyze', component: AnalyzeView },
    { path: '/lights', name: 'lights', component: LightsView },
    { path: '/lights/:id', name: 'light', component: LightDetailView, props: true },
    { path: '/analyses', name: 'analyses', component: AnalysesView },
    { path: '/analyses/:id', name: 'analysis', component: AnalysisDetailView, props: true },
    { path: '/settings', name: 'settings', component: SettingsView },
    { path: '/:path(.*)', redirect: '/' },
  ],
})
