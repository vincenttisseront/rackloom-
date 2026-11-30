export default defineNuxtRouteMiddleware(async (to) => {
  const session = useSession()
  if (session.value === null) {
    try {
      session.value = await useApi().get<SessionInfo>('/session')
    } catch {
      session.value = null
    }
  }
  const anonymousPages = ['/connexion', '/amorcage']
  if (!session.value && !anonymousPages.includes(to.path)) {
    return navigateTo({ path: '/connexion', query: to.fullPath !== '/' ? { suite: to.fullPath } : {} })
  }
  if (session.value && anonymousPages.includes(to.path)) return navigateTo('/')
})
