import {
  createRootRoute,
  createRoute,
  createRouter,
  lazyRouteComponent,
  Link,
} from '@tanstack/react-router';
import { Failure, Notice } from './components/Notice';
import { Shell } from './components/Shell';
import { Fleet } from './pages/Fleet';

const root = createRootRoute({
  component: Shell,
  errorComponent: ({ error, reset }) => <Failure error={error} onRetry={reset} />,
  notFoundComponent: () => (
    <Notice title="This page does not exist">
      <Link to="/">Go to the fleet</Link>
    </Notice>
  ),
});
const fleet = createRoute({ getParentRoute: () => root, path: '/', component: Fleet });
const asset = createRoute({
  getParentRoute: () => root,
  path: '/bearings/$id',
  component: lazyRouteComponent(() => import('./pages/Asset'), 'Asset'),
});
const lab = createRoute({
  getParentRoute: () => root,
  path: '/lab',
  component: lazyRouteComponent(() => import('./pages/Lab'), 'Lab'),
});

export const router = createRouter({
  routeTree: root.addChildren([fleet, asset, lab]),
  defaultPreload: 'intent',
});

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
