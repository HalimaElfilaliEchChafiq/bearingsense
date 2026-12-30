import type { Preview } from '@storybook/react-vite';
import '../src/styles/tokens.css';
import '../src/styles/base.css';

/** Scans run on demand here; `pnpm test:stories` scans every story in CI. */
const preview: Preview = {
  parameters: { layout: 'padded' },
  initialGlobals: { a11y: { manual: true } },
};
export default preview;
