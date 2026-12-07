import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: '/manager/lab' },
    {
      path: '/manager',
      name: 'Layout',
      component: () => import('@/layouts/Layout.vue'),
      children: [
        { path: 'lab', name: 'Lab', component: () => import('@/views/Lab.vue') },
        { path: 'my', name: 'MyBooking', component: () => import('@/views/MyBooking.vue') },
        { path: 'audit', name: 'Audit', component: () => import('@/views/Audit.vue') },
        { path: 'chat', name: 'AiChat', component: () => import('@/views/AiChat.vue') }
      ]
    },
    { path: '/login', name: 'Login', component: () => import('@/views/Login.vue') },
    { path: '/register', name: 'Register', component: () => import('@/views/Register.vue') }
  ]
})

// 未登录跳登录页
router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (!token && to.path !== '/login' && to.path !== '/register') {
    return '/login'
  }
  return true
})

export default router
