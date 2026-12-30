import { useQuery } from '@tanstack/react-query';
import { useNavigate } from '@tanstack/react-router';
import { Command } from 'cmdk';
import { bearingName } from '@/lib/format';
import { fleetQuery } from '@/lib/queries';
import { stageLabel } from './Status';
import styles from './Shell.module.css';

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export default function Palette({ open, onOpenChange }: Props) {
  const fleet = useQuery(fleetQuery);
  const navigate = useNavigate();
  const go = (action: () => void) => {
    onOpenChange(false);
    action();
  };

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label="Find a bearing or a page"
      overlayClassName={styles.overlay ?? ''}
      contentClassName={styles.palette ?? ''}
    >
      <Command.Input placeholder="Bearing or page…" />
      <Command.List>
        <Command.Empty>Nothing matches.</Command.Empty>
        <Command.Group heading="Bearings">
          {(fleet.data?.bearings ?? []).map((row) => (
            <Command.Item
              key={row.bearing_id}
              value={`${bearingName(row.bearing_id)} ${stageLabel(row.stage)}`}
              onSelect={() => {
                go(() => void navigate({ to: '/bearings/$id', params: { id: row.bearing_id } }));
              }}
            >
              {bearingName(row.bearing_id)}
              <span className="muted">{stageLabel(row.stage)}</span>
            </Command.Item>
          ))}
        </Command.Group>
        <Command.Group heading="Pages">
          <Command.Item
            onSelect={() => {
              go(() => void navigate({ to: '/' }));
            }}
          >
            Fleet
          </Command.Item>
          <Command.Item
            onSelect={() => {
              go(() => void navigate({ to: '/lab' }));
            }}
          >
            Model lab
          </Command.Item>
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}
