import {
  createRootRoute,
  createRoute,
  createRouter,
  lazyRouteComponent,
  Link,
} from '@tanstack/react-router';
import { Failure, Notice } from './components/Notice';
import { Shell } from './components/Shell';
import { bearingQuery, client, reportQuery } from './lib/queries';
import { Fleet, fleetSearch } from './pages/Fleet';

const root = createRootRoute({
  component: Shell,
  errorComponent: ({ error, reset }) => <Failure error={error} onRetry={reset} />,
  notFoundComponent: () => (
    <Notice title="This page does not exist">
      <Link to="/">Go to the fleet</Link>
    </Notice>
  ),
});
const fleet = createRoute({
  getParentRoute: () => root,
  path: '/',
  validateSearch: fleetSearch,
  component: Fleet,
});
// The loaders start the requests while the code of the page still downloads.
// The page itself shows a failure and offers a retry.
const ignore = () => undefined;
const asset = createRoute({
  getParentRoute: () => root,
  path: '/bearings/$id',
  loader: ({ params }) => {
    client.query(bearingQuery(params.id)).catch(ignore);
    client.query(reportQuery).catch(ignore);
  },
  component: lazyRouteComponent(() => import('./pages/Asset'), 'Asset'),
});
const lab = createRoute({
  getParentRoute: () => root,
  path: '/lab',
  loader: () => {
    client.query(reportQuery).catch(ignore);
  },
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
