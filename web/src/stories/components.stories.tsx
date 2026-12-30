import type { Meta, StoryObj } from '@storybook/react-vite';
import { Pause, Play } from 'lucide-react';
import { CoverageChart } from '@/charts/CoverageChart';
import { ScoreChart } from '@/charts/ScoreChart';
import { Trace } from '@/charts/Trace';
import { Button, ButtonLink, IconButton } from '@/components/Button';
import { Drivers } from '@/components/Drivers';
import { Interval } from '@/components/Interval';
import { Failure, Notice, Skeleton } from '@/components/Notice';
import { Sparkline } from '@/components/Sparkline';
import { Status } from '@/components/Status';
import { ApiError } from '@/lib/api';
import { report, row } from './fixtures';

const meta: Meta = { title: 'Components' };
export default meta;
type Story = StoryObj;

const results = report().test;
const nothing = () => undefined;

export const StatusStates: Story = {
  render: () => (
    <>
      <Status stage="healthy" /> <Status stage="degrading" /> <Status stage="critical" />
    </>
  ),
};
export const Buttons: Story = {
  render: () => (
    <>
      <Button>Default</Button> <Button kind="primary">Primary</Button>{' '}
      <Button disabled>Disabled</Button> <ButtonLink href="/work-order.pdf">Link</ButtonLink>
    </>
  ),
};
export const IconButtons: Story = {
  render: () => (
    <>
      <IconButton label="Play">
        <Play size={16} aria-hidden />
      </IconButton>{' '}
      <IconButton label="Pause" disabled>
        <Pause size={16} aria-hidden />
      </IconButton>
    </>
  ),
};
export const IntervalNarrow: Story = {
  render: () => <Interval life={840} low={420} high={1500} max={14400} />,
};
export const IntervalBeyondTheAxis: Story = {
  render: () => <Interval life={7400} low={5100} high={120000} max={14400} />,
};
export const DriversList: Story = { render: () => <Drivers drivers={row().drivers} /> };
export const DriversEmpty: Story = { render: () => <Drivers drivers={[]} /> };
export const SparklineRising: Story = {
  render: () => <Sparkline values={row().trend} max={5} label="Vibration level, rising" />,
};
export const SparklineOnePoint: Story = {
  render: () => <Sparkline values={[1]} max={5} label="Vibration level, one reading" />,
};
export const Empty: Story = {
  render: () => (
    <Notice title="No bearings yet">
      <p>Create the sample fleet, then reload this page.</p>
    </Notice>
  ),
};
export const ServiceDown: Story = {
  render: () => (
    <Failure
      error={new ApiError(0, 'The BearingSense service did not answer.')}
      onRetry={nothing}
    />
  ),
};
export const Loading: Story = { render: () => <Skeleton height={46} /> };
export const TraceQuiet: Story = {
  render: () => <Trace low={[-0.4, -0.3, -0.5]} high={[0.4, 0.5, 0.3]} />,
};
export const TraceWithoutRecording: Story = { render: () => <Trace low={[]} high={[]} /> };
export const TraceWithImpulse: Story = {
  render: () => <Trace low={[-1, -18, -2]} high={[1, 21, 2]} />,
};
export const Scores: Story = {
  render: () => (
    <ScoreChart models={Object.entries(results?.models ?? {})} product="catboost_pair" />
  ),
};
export const Coverage: Story = {
  render: () => <CoverageChart curve={results?.coverage.curve ?? []} />,
};
