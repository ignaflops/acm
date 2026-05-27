import {
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
} from '@tanstack/react-router';
import { AppShell } from './components/AppShell';
import { CommandPage } from './routes/index';
import { ActivityPage } from './routes/activity';
import { SkillsPage } from './routes/skills';

const rootRoute = createRootRoute({
  component: () => (
    <AppShell>
      <Outlet />
    </AppShell>
  ),
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: CommandPage,
});

const activityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/activity',
  component: ActivityPage,
});

const skillsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/skills',
  component: SkillsPage,
});

export const routeTree = rootRoute.addChildren([
  indexRoute,
  activityRoute,
  skillsRoute,
]);

export type Router = ReturnType<typeof createRouter>;
