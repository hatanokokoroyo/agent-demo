import { createRouter, createWebHistory } from 'vue-router'

import WorkspaceView from '../views/WorkspaceView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      redirect: '/sessions',
    },
    {
      path: '/sessions/:sessionId?',
      name: 'workspace',
      component: WorkspaceView,
    },
  ],
})
