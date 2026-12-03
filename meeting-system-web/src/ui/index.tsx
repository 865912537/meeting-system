/* eslint-disable @typescript-eslint/no-explicit-any */
/**
 * AntD -> BoardUI compatibility layer.
 * Re-exports BoardUI primitives under the AntD names used by the meeting
 * system so business pages only need to change their import statement.
 * All visuals are rendered by BoardUI components + Tailwind design tokens.
 */
import React, {
  createContext,
  forwardRef,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { createPortal } from 'react-dom';
import {
  Button as BoardButtonBase,
  ButtonLink,
} from '@/components/base/buttons/button';

// BoardUI Button is typed with native button props; React Aria's press events
// (onPress / isPending / isDisabled) are accepted at runtime. Loosen the type
// so our compat layer can use them without casts at every call site.
const BoardButton = BoardButtonBase as React.ComponentType<any>;
import {
  Input as BoardInput,
  TextField as BoardTextField,
  InputBase as BoardInputBase,
} from '@/components/base/input/input';

// BoardUI's InputBase speaks React Aria props (value/isDisabled/onChange(value)).
// Loosen its type so our compat layer can pass both native and Aria props.
const InputBase = BoardInputBase as React.ComponentType<any>;
import { Textarea as BoardTextarea } from '@/components/base/textarea/textarea';
import {
  Select as BoardSelect,
  SelectItem,
} from '@/components/base/select/select';
import {
  Modal as BoardModal,
  ModalHeader,
  ModalBody,
  ModalFooter,
  AlertDialog,
} from '@/components/base/modal/modal';
import {
  DialogTrigger,
  ModalOverlay,
  Modal as RACModal,
  Collection,
  ListBoxItem,
} from 'react-aria-components';
import { Checkbox as BoardCheckbox } from '@/components/base/checkbox/checkbox';
import { Switch as BoardSwitch } from '@/components/base/switch/switch';
import { NumberField as BoardNumberField } from '@/components/base/number-field/number-field';
import { Chip, CHIP_COLORS, type ChipColor } from '@/components/base/badges/chip';
import { Counter } from '@/components/base/badges/counter';
import { Tooltip as BoardTooltip, TooltipTrigger } from '@/components/base/tooltip/tooltip';
import { Spinner } from '@/components/base/spinner/spinner';
import { toast, Toaster } from '@/components/base/toast/toast';
import { Tabs as BoardTabs, TabList, Tab, TabPanel } from '@/components/base/tabs/tabs';
import { Divider as BoardDivider } from '@/components/base/divider/divider';
import { TreeView as BoardTreeView, TreeViewItem } from '@/components/base/tree-view/tree-view';
import { FileUpload } from '@/components/base/file-upload/file-upload';
import { ProgressBar } from '@/components/base/progress/progress';
import { StatusDot } from '@/components/base/badges/status-dot';
import { cx } from '@/utils/cx';
import dayjs from 'dayjs';

export { default as Form } from './Form';
export { useWatch } from './Form';

/* -------------------------------------------------------------------------- */
/* message / notification (AntD imperative API)                               */
/* -------------------------------------------------------------------------- */

type MessageType = 'success' | 'error' | 'warning' | 'info' | 'loading';

const messageColors: Record<MessageType, ChipColor> = {
  success: 'lime',
  error: 'rose',
  warning: 'orange',
  info: 'blue',
  loading: 'neutral',
};

function showMessage(content: React.ReactNode, type: MessageType = 'info', duration = 3) {
  return toast(content, {
    status: type === 'error' ? 'error' : type === 'success' ? 'success' : type === 'warning' ? 'information' : 'information',
    duration: duration * 1000,
  } as any);
}

export const message = {
  success: (content: React.ReactNode, duration?: number) => showMessage(content, 'success', duration),
  error: (content: React.ReactNode, duration?: number) => showMessage(content, 'error', duration),
  warning: (content: React.ReactNode, duration?: number) => showMessage(content, 'warning', duration),
  info: (content: React.ReactNode, duration?: number) => showMessage(content, 'info', duration),
  loading: (content: React.ReactNode, duration?: number) => showMessage(content, 'loading', duration),
  open: (options: { content?: React.ReactNode; type?: MessageType; duration?: number }) =>
    showMessage(options.content, options.type ?? 'info', options.duration),
  destroy: () => {},
};

export const notification = {
  success: (options: { message?: React.ReactNode; description?: React.ReactNode }) =>
    showMessage(<span><b>{options.message}</b>{options.description ? <span className="block text-text-secondary">{options.description}</span> : null}</span>, 'success'),
  error: (options: { message?: React.ReactNode; description?: React.ReactNode }) =>
    showMessage(<span><b>{options.message}</b>{options.description ? <span className="block text-text-secondary">{options.description}</span> : null}</span>, 'error'),
  info: (options: { message?: React.ReactNode; description?: React.ReactNode }) =>
    showMessage(<span><b>{options.message}</b>{options.description ? <span className="block text-text-secondary">{options.description}</span> : null}</span>, 'info'),
  warning: (options: { message?: React.ReactNode; description?: React.ReactNode }) =>
    showMessage(<span><b>{options.message}</b>{options.description ? <span className="block text-text-secondary">{options.description}</span> : null}</span>, 'warning'),
  destroy: () => {},
};

/* -------------------------------------------------------------------------- */
/* imperative confirm dialog (modal.confirm)                                  */
/* -------------------------------------------------------------------------- */

type ConfirmOptions = {
  title?: React.ReactNode;
  content?: React.ReactNode;
  okText?: string;
  cancelText?: string;
  okButtonProps?: { danger?: boolean };
  onOk?: () => void | Promise<void>;
  onCancel?: () => void;
  centered?: boolean;
  width?: number;
};

interface ConfirmState extends ConfirmOptions {
  open: boolean;
  busy: boolean;
}

const ConfirmContext = createContext<{
  confirm: (options: ConfirmOptions) => void;
}>({ confirm: () => {} });

function ConfirmHost({ children }: { children?: React.ReactNode }) {
  const [state, setState] = useState<ConfirmState>({ open: false, busy: false });
  const confirm = useCallback((options: ConfirmOptions) => {
    setState({ ...options, open: true, busy: false });
  }, []);
  const close = useCallback(() => {
    setState((s) => ({ ...s, open: false }));
  }, []);

  return (
    <ConfirmContext.Provider value={{ confirm }}>
      {children}
      {state.open && (
        <AlertDialog
          isOpen
          variant={state.okButtonProps?.danger ? 'danger' : 'default'}
          title={state.title as any}
          description={state.content as any}
          confirmLabel={state.okText ?? '确定'}
          cancelLabel={state.cancelText ?? '取消'}
          isDismissable
          onCancel={() => { state.onCancel?.(); close(); }}
          onConfirm={async () => {
            await state.onOk?.();
            close();
          }}
        />
      )}
    </ConfirmContext.Provider>
  );
}

/* -------------------------------------------------------------------------- */
/* App.useApp()                                                                */
/* -------------------------------------------------------------------------- */

export const App = Object.assign(
  function App({ children }: { children: React.ReactNode }) {
    return (
      <ConfirmHost>
        <RegisterGlobalConfirm />
        {children}
        <Toaster position="top-end" className="app-toaster-top" />
      </ConfirmHost>
    );
  },
  {
    useApp: () => {
      const { confirm } = useContext(ConfirmContext);
      return { message, notification, modal: { confirm } };
    },
  },
);

/** Standalone modal.confirm for code paths outside App context. */
let globalConfirm: ((options: ConfirmOptions) => void) | null = null;
// Some pages call the static Modal.confirm during their first render, before
// the App host has registered its dialog handler. Queue those early requests
// and flush them once registration completes.
let pendingConfirm: ConfirmOptions | null = null;
export const modal = {
  confirm: (options: ConfirmOptions) => {
    if (globalConfirm) globalConfirm(options);
    else pendingConfirm = options;
  },
};
function RegisterGlobalConfirm() {
  const { confirm } = useContext(ConfirmContext);
  useEffect(() => {
    globalConfirm = confirm;
    if (pendingConfirm) {
      const queued = pendingConfirm;
      pendingConfirm = null;
      // Defer to the next tick so the dialog host is fully mounted.
      setTimeout(() => confirm(queued), 0);
    }
  }, [confirm]);
  return null;
}

/* -------------------------------------------------------------------------- */
/* Button                                                                      */
/* -------------------------------------------------------------------------- */

type AntdButtonType = 'primary' | 'default' | 'text' | 'link' | 'ghost' | 'dashed';
type AntdButtonSize = 'small' | 'middle' | 'large';

function mapButtonVariant(type?: AntdButtonType, danger?: boolean): 'primary' | 'secondary' | 'ghost' | 'danger' {
  if (danger) return 'danger';
  if (type === 'primary') return 'primary';
  if (type === 'ghost' || type === 'text' || type === 'link' || type === 'dashed') return 'ghost';
  return 'secondary';
}

function mapButtonSize(size?: AntdButtonSize | string): 'medium' | 'small' | 'xs' {
  if (size === 'small') return 'small';
  if (size === 'large') return 'medium';
  return 'medium';
}

export interface ButtonProps {
  type?: AntdButtonType;
  size?: AntdButtonSize | string;
  danger?: boolean;
  ghost?: boolean;
  loading?: boolean;
  icon?: React.ReactNode;
  shape?: 'circle' | 'round';
  block?: boolean;
  href?: string;
  target?: string;
  children?: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
  onClick?: (e: React.MouseEvent<HTMLButtonElement>) => void;
  onPress?: () => void;
  disabled?: boolean;
  htmlType?: 'button' | 'submit' | 'reset';
  title?: string;
  [key: string]: any;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { type, size, danger, loading, icon, shape, block, href, children, className, style, onClick, onPress, disabled, htmlType, ...rest },
  ref,
) {
  const iconOnly = !!icon && (children === undefined || children === null || children === '');
  // BoardUI Button is a native <button>: it only understands `onClick` and
  // `disabled`. React Aria's `onPress` / `isDisabled` are silently ignored by
  // the DOM, which made every wired-up button appear dead.
  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    onPress?.();
    onClick?.(e);
  };
  const common = {
    variant: mapButtonVariant(type, danger),
    size: mapButtonSize(size),
    iconOnly,
    disabled: disabled || loading,
    onClick: handleClick,
    'aria-label': rest['aria-label'] ?? (typeof children === 'string' ? children : undefined),
    className: cx(block && 'w-full', shape === 'circle' && 'rounded-full', className),
    style,
    ...rest,
  };
  // BoardUI renders `leadingIcon` as a component (<Leading />) and, critically,
  // does NOT render `children` when iconOnly is true. AntD passes `icon` as an
  // element, so wrap it in a component and hand it to `leadingIcon` — otherwise
  // icon-only buttons collapse into empty coloured squares.
  const Leading = icon
    ? (iconProps: { className?: string } = {}) => (
        <span className={cx('inline-flex shrink-0 items-center justify-center text-[15px]', iconProps.className)}>
          {icon}
        </span>
      )
    : undefined;
  if (href) {
    return <ButtonLink href={href} target={rest.target} leadingIcon={Leading as any} {...(common as any)}>{children}</ButtonLink>;
  }
  return (
    <BoardButton
      ref={ref}
      type={htmlType ?? 'button'}
      leadingIcon={Leading as any}
      {...(common as any)}
    >
      {children}
    </BoardButton>
  );
});

export const ButtonGroup = ({ children, className }: { children?: React.ReactNode; className?: string }) => (
  <div className={cx('inline-flex items-center gap-2', className)}>{children}</div>
);

/* -------------------------------------------------------------------------- */
/* Input / TextArea / InputNumber                                              */
/* -------------------------------------------------------------------------- */

export interface InputProps {
  value?: string | number;
  defaultValue?: string | number;
  onChange?: (e: { target: { value: string } }) => void;
  onBlur?: () => void;
  placeholder?: string;
  disabled?: boolean;
  readOnly?: boolean;
  maxLength?: number;
  minLength?: number;
  showCount?: boolean;
  prefix?: React.ReactNode;
  suffix?: React.ReactNode;
  size?: string;
  type?: string;
  className?: string;
  style?: React.CSSProperties;
  id?: string;
  autoFocus?: boolean;
  [key: string]: any;
}

function toEvent(value: string) {
  return { target: { value } };
}

const InputBaseComponent = forwardRef<HTMLInputElement, InputProps>(function Input(
  { value, defaultValue, onChange, onBlur, placeholder, disabled, readOnly, maxLength, showCount, prefix, suffix, className, style, id, autoFocus, type, ...rest },
  ref,
) {
  const [internal, setInternal] = useState(String(defaultValue ?? ''));
  const current = value === undefined ? internal : String(value ?? '');
  return (
    <div className={cx('flex flex-col gap-1', className)} style={style}>
      <BoardTextField
        value={current}
        isDisabled={disabled}
        isReadOnly={readOnly}
        onChange={(v: string) => {
          if (value === undefined) setInternal(v);
          onChange?.(toEvent(v));
        }}
        aria-label={rest['aria-label'] ?? placeholder}
      >
        <InputBase
          ref={ref}
          id={id}
          type={type}
          placeholder={placeholder}
          maxLength={maxLength}
          autoFocus={autoFocus}
          onBlur={onBlur}
          leadingAddon={prefix}
          trailingAddon={suffix}
        />
      </BoardTextField>
      {showCount && maxLength ? (
        <span className="self-end text-caption-1 text-text-tertiary">{current.length}/{maxLength}</span>
      ) : null}
    </div>
  );
});

// Input is exported after TextArea is defined (see below) so TextArea can be
// attached as a typed static member.

export const TextArea = forwardRef<HTMLTextAreaElement, InputProps & { rows?: number; autoSize?: boolean | { minRows?: number; maxRows?: number } }>(function TextArea(
  { value, defaultValue, onChange, onBlur, placeholder, disabled, readOnly, maxLength, showCount, rows = 3, autoSize, className, style, id, ...rest },
  ref,
) {
  const [internal, setInternal] = useState(String(defaultValue ?? ''));
  const current = value === undefined ? internal : String(value ?? '');
  const minRows = typeof autoSize === 'object' ? autoSize.minRows : undefined;
  const maxRows = typeof autoSize === 'object' ? autoSize.maxRows : undefined;
  return (
    <div className={cx('flex flex-col gap-1', className)} style={style}>
      <BoardTextarea
        ref={ref}
        id={id}
        value={current}
        isDisabled={disabled}
        isReadOnly={readOnly}
        placeholder={placeholder}
        maxLength={maxLength}
        rows={minRows ?? rows}
        autoResize={!!autoSize}
        maxRows={maxRows}
        onBlur={onBlur}
        aria-label={rest['aria-label'] ?? placeholder}
        onChange={(v: string) => {
          if (value === undefined) setInternal(v);
          onChange?.(toEvent(v));
        }}
      />
      {showCount && maxLength ? (
        <span className="self-end text-caption-1 text-text-tertiary">{current.length}/{maxLength}</span>
      ) : null}
    </div>
  );
});

export const Input = Object.assign(InputBaseComponent, {
  TextArea,
  Password: forwardRef<HTMLInputElement, InputProps>(function Password(props, ref) {
    return <InputBaseComponent {...props} type="password" ref={ref} />;
  }),
  Search: forwardRef<HTMLInputElement, InputProps & { onSearch?: (value: string) => void; enterButton?: React.ReactNode }>(function Search({ onSearch, enterButton, ...props }, ref) {
    const [text, setText] = useState('');
    return (
      <div className="flex items-center gap-2">
        <InputBaseComponent
          {...props}
          ref={ref}
          value={text}
          onChange={(e) => { setText(e.target.value); props.onChange?.(e); }}
        />
        <BoardButton variant="secondary" size="small" onClick={() => onSearch?.(text)}>搜索</BoardButton>
      </div>
    );
  }),
});

export interface InputNumberProps {
  value?: number;
  defaultValue?: number;
  onChange?: (value: number | null) => void;
  min?: number;
  max?: number;
  step?: number;
  placeholder?: string;
  disabled?: boolean;
  precision?: number;
  className?: string;
  style?: React.CSSProperties;
  id?: string;
  addonAfter?: React.ReactNode;
  [key: string]: any;
}

export const InputNumber = forwardRef<HTMLInputElement, InputNumberProps>(function InputNumber(
  { value, defaultValue, onChange, min, max, step = 1, placeholder, disabled, precision, className, style, id, addonAfter },
  ref,
) {
  const [internal, setInternal] = useState<number | null>(defaultValue ?? null);
  const current = value === undefined ? internal : value;
  return (
    <div className={cx('flex items-center gap-2', className)} style={style}>
      <BoardNumberField
        aria-label={placeholder}
        value={current ?? undefined}
        minValue={min}
        maxValue={max}
        step={step}
        isDisabled={disabled}
        onChange={(v: number) => {
          const n = precision !== undefined ? Number(v.toFixed(precision)) : v;
          if (value === undefined) setInternal(n);
          onChange?.(n);
        }}
        className="min-w-0 flex-1"
      />
      {addonAfter ? <span className="shrink-0 text-text-secondary">{addonAfter}</span> : null}
      <span ref={ref as any} id={id} className="hidden" />
    </div>
  );
});

/* -------------------------------------------------------------------------- */
/* Select                                                                      */
/* -------------------------------------------------------------------------- */

export interface SelectOption {
  label?: React.ReactNode;
  value?: string | number;
  children?: SelectOption[];
  disabled?: boolean;
  options?: SelectOption[];
  [key: string]: any;
}

export interface SelectProps {
  value?: string | number | (string | number)[] | null;
  defaultValue?: string | number;
  onChange?: (value: any, option?: any) => void;
  options?: SelectOption[];
  placeholder?: string;
  disabled?: boolean;
  allowClear?: boolean;
  showSearch?: boolean;
  mode?: 'multiple' | 'tags';
  maxTagCount?: number;
  size?: string;
  className?: string;
  style?: React.CSSProperties;
  id?: string;
  onSearch?: (value: string) => void;
  filterOption?: boolean | ((input: string, option: any) => boolean);
  getPopupContainer?: any;
  popupMatchSelectWidth?: boolean;
  onChangeCapture?: any;
  [key: string]: any;
}

function flattenOptions(options?: SelectOption[], acc: SelectOption[] = []): SelectOption[] {
  (options ?? []).forEach((opt) => {
    if (opt.children) flattenOptions(opt.children, acc);
    else if (opt.options) flattenOptions(opt.options, acc);
    else acc.push(opt);
  });
  return acc;
}

/** Multi-select built from BoardUI field chrome + Checkbox rows. */
/**
 * 下拉面板定位：菜单用 Portal 渲染到 body（fixed 定位），避免被 Modal 的
 * overflow-clip / overflow-y-auto 裁剪。返回触发器 rect 供面板定位。
 */
function useDropdownPortal(open: boolean, triggerRef: React.RefObject<HTMLElement>) {
  const [rect, setRect] = useState<{ top: number; left: number; width: number; placeBelow: boolean } | null>(null);
  useLayoutEffect(() => {
    if (!open || !triggerRef.current) { setRect(null); return; }
    const update = () => {
      const el = triggerRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const spaceBelow = window.innerHeight - r.bottom;
      const placeBelow = spaceBelow > 220 || spaceBelow > r.top;
      setRect({
        top: placeBelow ? r.bottom + 4 : r.top - 4,
        left: r.left,
        width: r.width,
        placeBelow,
      });
    };
    update();
    window.addEventListener('scroll', update, true);
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update, true);
      window.removeEventListener('resize', update);
    };
  }, [open, triggerRef]);
  return rect;
}

const MultiSelect = forwardRef<HTMLDivElement, {
  options?: SelectOption[];
  value?: string[];
  onChange?: (keys: string[]) => void;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
  style?: React.CSSProperties;
  searchable?: boolean;
  onSearch?: (query: string) => void;
}>(function MultiSelect({ options = [], value = [], onChange, placeholder, disabled, className, style, searchable, onSearch }, ref) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const rect = useDropdownPortal(open, triggerRef);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      const t = e.target as Node;
      if (rootRef.current?.contains(t) || panelRef.current?.contains(t)) return;
      setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  const selected = value.map(String);
  const visible = query
    ? options.filter((o) => String(o.label ?? o.value).toLowerCase().includes(query.toLowerCase()))
    : options;
  const labels = options.filter((o) => selected.includes(String(o.value))).map((o) => String(o.label ?? o.value));
  const toggle = (key: string, checked: boolean) => {
    const next = checked ? [...selected, key] : selected.filter((k) => k !== key);
    onChange?.(next);
  };
  return (
    <div ref={ref} className={cx('relative', className)} style={style}>
      <div ref={rootRef}>
        <button
          ref={triggerRef}
          type="button"
          disabled={disabled}
          className={cx(
            'flex min-h-9 w-full items-center justify-between gap-1.5 rounded-2lg border border-border-button-default bg-background-primary-default px-2.5 py-2 text-start shadow-xs',
            'text-body-medium text-text-primary hover:bg-background-primary-hover',
            disabled && 'cursor-not-allowed bg-background-primary-disabled text-text-tertiary',
          )}
          onClick={() => setOpen((o) => !o)}
        >
          <span className="min-w-0 flex-1 truncate">
            {labels.length ? labels.join('、') : <span className="text-text-tertiary">{placeholder ?? '请选择'}</span>}
          </span>
          <span className="shrink-0 text-text-secondary">⌄</span>
        </button>
        {open && rect ? createPortal(
          <div
            ref={panelRef}
            className="fixed z-[2000] max-h-60 overflow-y-auto rounded-2lg border border-border-button-default bg-background-primary-default p-2 shadow-lg"
            style={{ top: rect.placeBelow ? rect.top : undefined, bottom: rect.placeBelow ? undefined : rect.top, left: rect.left, width: rect.width }}
          >
            {searchable ? (
              <BoardInput
                value={query}
                placeholder="搜索…"
                aria-label="搜索选项"
                onChange={(v: string) => { setQuery(v); onSearch?.(v); }}
                size="small"
                className="mb-2"
              />
            ) : null}
            <div className="flex flex-col gap-0.5">
              {visible.map((opt, i) => {
                const key = String(opt.value);
                return (
                  <label key={`${key}-${i}`} className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-body-medium hover:bg-background-secondary-hover">
                    <BoardCheckbox
                      isSelected={selected.includes(key)}
                      isDisabled={opt.disabled || disabled}
                      onChange={(checked: boolean) => toggle(key, checked)}
                    />
                    <span className="min-w-0 flex-1 truncate">{opt.label ?? String(opt.value)}</span>
                  </label>
                );
              })}
              {!visible.length ? <div className="py-3 text-center text-body-2-medium text-text-tertiary">暂无选项</div> : null}
            </div>
          </div>, document.body
        ) : null}
      </div>
    </div>
  );
});

export const Select = forwardRef<HTMLDivElement, SelectProps>(function Select(
  { value, defaultValue, onChange, options, placeholder, disabled, allowClear, mode, className, style, id, onSearch, getPopupContainer, popupMatchSelectWidth, ...rest },
  ref,
) {
  const flat = useMemo(() => flattenOptions(options), [options]);
  const [query, setQuery] = useState('');
  const isMultiple = mode === 'multiple' || mode === 'tags';
  const arrValue = Array.isArray(value) ? value.map(String) : value !== undefined && value !== null ? [String(value)] : [];
  const singleValue = arrValue[0] ?? '';

  const handleSingle = useCallback((key: any) => {
    const next = String(key);
    if (next === '__clear__') { onChange?.(undefined, undefined); return; }
    const opt = flat.find((o) => String(o.value) === next);
    onChange?.(opt?.value ?? next, opt);
  }, [flat, onChange]);

  const handleMultiple = useCallback((keys: any) => {
    const selected = Array.from(keys as Iterable<string>).filter((k) => k !== '__clear__');
    const next = selected.map((k) => flat.find((o) => String(o.value) === k)?.value ?? k);
    onChange?.(next, flat.filter((o) => selected.includes(String(o.value))));
  }, [flat, onChange]);

  const filtered = query && onSearch
    ? flat.filter((o) => String(o.label ?? o.value).toLowerCase().includes(query.toLowerCase()))
    : flat;

  if (isMultiple) {
    return (
      <MultiSelect
        ref={ref}
        options={filtered}
        value={arrValue}
        onChange={handleMultiple}
        placeholder={placeholder}
        disabled={disabled}
        className={className}
        style={style}
        searchable={!!onSearch}
        onSearch={(q) => { setQuery(q); onSearch?.(q); }}
      />
    );
  }

  return (
    <BoardSelect
      ref={ref}
      aria-label={placeholder}
      selectedKey={singleValue || undefined}
      onSelectionChange={handleSingle}
      isDisabled={disabled}
      className={cx('w-full', className)}
      style={style as any}
      placeholder={placeholder as any}
    >
      {allowClear ? <SelectItem id="__clear__" textValue="清空"><span className="text-text-tertiary">清空选择</span></SelectItem> : null}
      <Collection items={filtered}>
        {(opt: SelectOption) => (
          <SelectItem key={String(opt.value)} id={String(opt.value)} textValue={String(opt.label ?? opt.value)} isDisabled={opt.disabled}>
            {opt.label ?? String(opt.value)}
          </SelectItem>
        )}
      </Collection>
    </BoardSelect>
  );
});

export const Option = (props: SelectOption) => null;

/* -------------------------------------------------------------------------- */
/* Modal                                                                       */
/* -------------------------------------------------------------------------- */

export interface ModalProps {
  open?: boolean;
  visible?: boolean;
  title?: React.ReactNode;
  children?: React.ReactNode;
  onCancel?: () => void;
  onOk?: () => void | Promise<void>;
  okText?: string;
  cancelText?: string;
  footer?: React.ReactNode | null;
  width?: number | string;
  destroyOnClose?: boolean;
  centered?: boolean;
  className?: string;
  style?: React.CSSProperties;
  [key: string]: any;
}

function ModalInner(props: ModalProps) {
  const isOpen = props.open ?? props.visible ?? false;
  const [busy, setBusy] = useState(false);
  const width = typeof props.width === 'number' ? props.width : undefined;
  const size = width && width > 720 ? 'xl' : width && width > 520 ? 'lg' : width && width > 400 ? 'md' : 'md';

  if (!isOpen) return null;
  return (
    <BoardModal
      isOpen={isOpen}
      onOpenChange={(open: boolean) => { if (!open) props.onCancel?.(); }}
      size={size as any}
      aria-label={typeof props.title === 'string' ? props.title : undefined}
    >
      {props.title ? <ModalHeader title={props.title as any} /> : null}
      <ModalBody>{props.children as any}</ModalBody>
      {props.footer !== null ? (
        <ModalFooter>
          {props.footer ?? (
            <>
              <BoardButton variant="secondary" size="small" onClick={() => props.onCancel?.()}>
                {props.cancelText ?? '取消'}
              </BoardButton>
              <BoardButton
                variant="primary"
                size="small"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try { await props.onOk?.(); } finally { setBusy(false); }
                }}
              >
                {props.okText ?? '确定'}
              </BoardButton>
            </>
          )}
        </ModalFooter>
      ) : null}
    </BoardModal>
  );
}

export const Modal = Object.assign(ModalInner, {
  confirm: (options: ConfirmOptions) => modal.confirm(options),
  destroyAll: () => {},
});

/* -------------------------------------------------------------------------- */
/* Table (AntD columns -> BoardUI-styled native table)                         */
/* -------------------------------------------------------------------------- */

export interface TableColumn {
  title?: React.ReactNode;
  dataIndex?: string | string[];
  key?: string;
  width?: number | string;
  render?: (value: any, record: any, index: number) => React.ReactNode;
  ellipsis?: boolean;
  fixed?: 'left' | 'right';
  align?: 'left' | 'center' | 'right';
  sorter?: any;
  className?: string;
}

export interface TableProps {
  dataSource?: any[];
  columns?: TableColumn[];
  rowKey?: string | ((record: any) => string);
  size?: 'small' | 'middle' | 'large';
  pagination?: false | { pageSize?: number; current?: number; showSizeChanger?: boolean; showTotal?: any; onChange?: any; total?: number };
  loading?: boolean;
  locale?: { emptyText?: React.ReactNode };
  scroll?: { x?: number | string; y?: number | string };
  onRow?: (record: any) => Record<string, any>;
  rowClassName?: string | ((record: any, index: number) => string);
  bordered?: boolean;
  className?: string;
  style?: React.CSSProperties;
  [key: string]: any;
}

export function Table(props: TableProps) {
  const rows = props.dataSource ?? [];
  const columns = props.columns ?? [];
  const [page, setPage] = useState(1);
  const pagination = props.pagination;
  const pageSize = pagination && typeof pagination === 'object' ? (pagination.pageSize ?? 10) : rows.length || 1;
  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const currentPage = pagination && typeof pagination === 'object' ? (pagination.current ?? page) : 1;
  const visible = pagination === false ? rows : rows.slice((currentPage - 1) * pageSize, currentPage * pageSize);
  const getKey = (record: any, index: number) => {
    if (typeof props.rowKey === 'function') return props.rowKey(record);
    return String(record?.[props.rowKey ?? 'id'] ?? index);
  };

  if (props.loading) {
    return <div className="flex justify-center py-12"><Spinner size="lg" /></div>;
  }
  if (!rows.length) {
    return <div className="py-12 text-center text-text-secondary">{props.locale?.emptyText ?? '暂无数据'}</div>;
  }

  return (
    <div className={cx('w-full overflow-x-auto rounded-2lg border border-border-button-default bg-background-primary-default', props.className)} style={props.style}>
      <table className="w-full border-collapse text-body-medium">
        <thead>
          <tr className="border-b border-border-button-default bg-background-secondary-default text-left">
            {columns.map((col, i) => (
              <th
                key={col.key ?? (Array.isArray(col.dataIndex) ? col.dataIndex.join('.') : col.dataIndex) ?? i}
                className={cx('whitespace-nowrap px-3 py-2 font-semibold text-text-secondary', props.size === 'small' && 'py-1.5 text-body-2-medium')}
                style={{ width: col.width, textAlign: col.align }}
              >
                {col.title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {visible.map((record, index) => (
            <tr
              key={getKey(record, index)}
              className={cx('border-b border-separator-border last:border-0 hover:bg-background-secondary-hover', typeof props.rowClassName === 'function' ? props.rowClassName(record, index) : props.rowClassName)}
              {...(props.onRow?.(record) ?? {})}
            >
              {columns.map((col, i) => {
                const raw = Array.isArray(col.dataIndex)
                  ? col.dataIndex.reduce((acc: any, key: string) => acc?.[key], record)
                  : (col.dataIndex ? record?.[col.dataIndex] : undefined);
                const content = col.render ? col.render(raw, record, index) : raw;
                return (
                  <td
                    key={col.key ?? (Array.isArray(col.dataIndex) ? col.dataIndex.join('.') : col.dataIndex) ?? i}
                    className={cx('px-3 py-2 align-middle text-text-primary', col.ellipsis && 'max-w-[320px] truncate', props.size === 'small' && 'py-1.5')}
                    style={{ textAlign: col.align }}
                  >
                    {content ?? <span className="text-text-tertiary">-</span>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {pagination !== false && totalPages > 1 && (
        <div className="flex items-center justify-end gap-2 border-t border-separator-border px-3 py-2">
          <BoardButton variant="secondary" size="xs" disabled={currentPage <= 1} onClick={() => {
            if (typeof pagination === 'object') pagination.onChange?.(currentPage - 1, pageSize);
            setPage((p) => Math.max(1, p - 1));
          }}>上一页</BoardButton>
          <span className="text-body-2-medium text-text-secondary">{currentPage} / {totalPages}</span>
          <BoardButton variant="secondary" size="xs" disabled={currentPage >= totalPages} onClick={() => {
            if (typeof pagination === 'object') pagination.onChange?.(currentPage + 1, pageSize);
            setPage((p) => Math.min(totalPages, p + 1));
          }}>下一页</BoardButton>
        </div>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Layout primitives                                                           */
/* -------------------------------------------------------------------------- */

export const Card = forwardRef<HTMLDivElement, {
  title?: React.ReactNode;
  extra?: React.ReactNode;
  size?: 'small' | 'default' | 'large';
  bordered?: boolean;
  bodyStyle?: React.CSSProperties;
  children?: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
  loading?: boolean;
}>(function Card({ title, extra, size, bordered = true, bodyStyle, children, className, style, loading }, ref) {
  return (
    <div
      ref={ref}
      className={cx(
        'flex flex-col rounded-2xl bg-background-primary-default shadow-xs',
        bordered && 'border border-border-button-default',
        size === 'small' ? 'p-4' : 'p-6',
        className,
      )}
      style={style}
    >
      {(title || extra) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <div className="text-body-large font-semibold text-text-primary">{title}</div>
          <div>{extra}</div>
        </div>
      )}
      <div style={bodyStyle}>
        {loading ? <div className="flex justify-center py-10"><Spinner /></div> : children}
      </div>
    </div>
  );
});

export const Space = forwardRef<HTMLDivElement, {
  direction?: 'horizontal' | 'vertical';
  size?: number | 'small' | 'middle' | 'large' | [number, number];
  wrap?: boolean;
  align?: string;
  children?: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
}>(function Space({ direction = 'horizontal', size = 8, wrap, align, children, className, style }, ref) {
  const gap = typeof size === 'number' ? size : size === 'small' ? 8 : size === 'middle' ? 16 : 24;
  return (
    <div
      ref={ref}
      className={cx('flex', direction === 'vertical' ? 'flex-col' : 'flex-row', wrap && 'flex-wrap', className)}
      style={{ gap, alignItems: align === 'center' ? 'center' : undefined, ...style }}
    >
      {children}
    </div>
  );
});

export const Row = forwardRef<HTMLDivElement, {
  gutter?: number | [number, number];
  align?: string;
  justify?: string;
  wrap?: boolean;
  children?: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
}>(function Row({ gutter = 0, align, justify, wrap = true, children, className, style }, ref) {
  const gap = Array.isArray(gutter) ? gutter[0] : gutter;
  const rowGap = Array.isArray(gutter) ? gutter[1] : 0;
  return (
    <div
      ref={ref}
      className={cx('flex', wrap && 'flex-wrap', className)}
      style={{ gap: `${rowGap}px ${gap}px`, alignItems: align === 'middle' ? 'center' : align, justifyContent: justify === 'space-between' ? 'space-between' : justify, ...style }}
    >
      {children}
    </div>
  );
});

export const Col = forwardRef<HTMLDivElement, {
  span?: number;
  xs?: number;
  sm?: number;
  md?: number;
  lg?: number;
  children?: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
}>(function Col({ span = 24, children, className, style }, ref) {
  return (
    <div ref={ref} className={className} style={{ width: `${(span / 24) * 100}%`, ...style }}>
      {children}
    </div>
  );
});

export const Layout = Object.assign(
  function Layout({ children, className, style, hasSider }: { children?: React.ReactNode; className?: string; style?: React.CSSProperties; hasSider?: boolean }) {
    // AntD Layout is a vertical flex by default; a Sider + nested Layout
    // composes horizontally because the Sider is fixed-position in this app.
    return <div className={cx('flex min-h-screen flex-col', hasSider && 'flex-row', className)} style={style}>{children}</div>;
  },
  {
    Header: ({ children, className, style }: any) => <header className={cx('shrink-0', className)} style={style}>{children}</header>,
    Sider: ({ children, className, style, width, theme: siderTheme }: any) => (
      <aside
        className={cx('shrink-0', siderTheme === 'dark' && 'bg-[#001529] text-white', className)}
        style={{ width, ...style }}
      >{children}</aside>
    ),
    Content: ({ children, className, style }: any) => <main className={cx('min-w-0 flex-1', className)} style={style}>{children}</main>,
    Footer: ({ children, className, style }: any) => <footer className={className} style={style}>{children}</footer>,
  },
);

type MenuItem = {
  key?: string;
  label?: React.ReactNode;
  icon?: React.ReactNode;
  children?: MenuItem[];
  type?: 'divider';
  disabled?: boolean;
  [key: string]: any;
};

const menuItemStyle = (selected: boolean, dark: boolean = false) => cx(
  'flex w-full cursor-pointer items-center gap-2 rounded-lg px-3 py-2.5 text-start text-body-medium transition-colors',
  selected
    ? 'bg-[#1b5fae] text-white'
    : dark
      ? 'text-[rgba(255,255,255,0.72)] hover:bg-white/10 hover:text-white'
      : 'text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary',
);

function MenuItems({
  items, selectedKeys, openKeys, onClick, depth = 0, dark = false,
}: {
  items: MenuItem[]; selectedKeys: string[]; openKeys: string[];
  onClick?: (info: { key: string }) => void; depth?: number; dark?: boolean;
}) {
  const [localOpen, setLocalOpen] = useState<Set<string>>(new Set());
  return (
    <div className="flex flex-col gap-0.5">
      {items.map((item) => {
        if (item.type === 'divider') return <BoardDivider key={item.key ?? Math.random()} className="my-1" />;
        const selected = selectedKeys.includes(String(item.key));
        const isOpen = openKeys.includes(String(item.key)) || localOpen.has(String(item.key));
        const hasChildren = !!item.children?.length;
        return (
          <div key={String(item.key)}>
            <button
              type="button"
              className={menuItemStyle(selected, dark)}
              style={{ paddingLeft: depth ? 12 + depth * 16 : undefined }}
              onClick={() => {
                if (hasChildren) setLocalOpen((prev) => {
                  const next = new Set(prev);
                  if (next.has(String(item.key))) next.delete(String(item.key));
                  else next.add(String(item.key));
                  return next;
                });
                else onClick?.({ key: String(item.key) });
              }}
            >
              {item.icon ? <span className="shrink-0 [&>svg]:text-[16px]">{item.icon}</span> : null}
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
              {hasChildren ? <span className={cx('shrink-0 transition-transform', isOpen && 'rotate-180')}>⌄</span> : null}
            </button>
            {hasChildren && isOpen ? (
              <MenuItems items={item.children!} selectedKeys={selectedKeys} openKeys={openKeys} onClick={onClick} depth={depth + 1} dark={dark} />
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

export const Menu = Object.assign(
  function Menu({ children, className, style, mode, selectedKeys, defaultSelectedKeys, defaultOpenKeys, openKeys, items, onClick, theme: menuTheme }: any) {
    return (
      <nav className={className} style={style}>
        {items?.length ? (
          <MenuItems
            items={items}
            selectedKeys={(selectedKeys ?? defaultSelectedKeys ?? []).map(String)}
            openKeys={(openKeys ?? defaultOpenKeys ?? []).map(String)}
            onClick={onClick}
            dark={menuTheme === 'dark'}
          />
        ) : children}
      </nav>
    );
  },
  {
    Item: ({ children, icon, className, onClick }: any) => <div className={className} onClick={onClick}>{icon}{children}</div>,
    SubMenu: ({ children, title, className }: any) => <div className={className}><div>{title}</div>{children}</div>,
    Divider: () => <BoardDivider />,
  },
);

/* -------------------------------------------------------------------------- */
/* Tag / Badge / Avatar / Statistic                                            */
/* -------------------------------------------------------------------------- */

const tagColorMap: Record<string, ChipColor> = {
  blue: 'blue', cyan: 'cyan', green: 'lime', lime: 'lime', orange: 'orange',
  red: 'rose', rose: 'rose', yellow: 'yellow', purple: 'purple', gray: 'gray',
  default: 'neutral', success: 'lime', error: 'rose', warning: 'orange', processing: 'blue',
  gold: 'yellow', volcano: 'orange', magenta: 'purple',
};

export function Tag({ color = 'default', children, className, style, closable, onClose, icon }: {
  color?: string;
  children?: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
  closable?: boolean;
  onClose?: () => void;
  icon?: React.ReactNode;
}) {
  return (
    <Chip
      color={tagColorMap[color] ?? 'neutral'}
      className={cx('status-tag', className)}
      style={style}
    >
      {icon ? <span className="status-tag-icon">{icon}</span> : null}
      {children}
      {closable ? <button type="button" aria-label="关闭" onClick={onClose} className="ms-1">×</button> : null}
    </Chip>
  );
}

export function Badge({ count, children, color = 'red', showZero, dot, overflowCount = 99, status, text, size, className }: {
  count?: number;
  children?: React.ReactNode;
  color?: string;
  showZero?: boolean;
  dot?: boolean;
  overflowCount?: number;
  status?: string;
  text?: string;
  size?: string;
  className?: string;
}) {
  void size;
  if (status !== undefined || text !== undefined) {
    return (
      <span className={cx('inline-flex items-center gap-1.5', className)}>
        <StatusDot color={status === 'success' ? 'green' : status === 'warning' ? 'yellow' : 'indigo'} />
        {text}
      </span>
    );
  }
  const visible = dot || (count !== undefined && (count > 0 || showZero));
  return (
    <span className={cx('relative inline-flex', className)}>
      {children}
      {visible ? (
        <span className="absolute -end-1 -top-1">
          <Counter color={color === 'red' ? 'primary' : 'neutral'}>
            {dot ? '' : (count ?? 0) > overflowCount ? `${overflowCount}+` : count}
          </Counter>
        </span>
      ) : null}
    </span>
  );
}

export function Avatar({ src, alt, icon, size = 36, className, style }: {
  src?: string; alt?: string; icon?: React.ReactNode; size?: number | string; className?: string; style?: React.CSSProperties;
}) {
  const dimension = typeof size === 'number' ? size : 36;
  return (
    <span
      className={cx('inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-background-secondary-default text-text-secondary', className)}
      style={{ width: dimension, height: dimension, ...style }}
    >
      {src ? <img src={src} alt={alt ?? ''} className="size-full object-cover" /> : (icon ?? (alt?.slice(0, 1) ?? '用'))}
    </span>
  );
}

export const Statistic = Object.assign(
  function Statistic({ title, value, suffix, prefix, precision, valueStyle, className, style }: {
    title?: React.ReactNode; value?: string | number; suffix?: React.ReactNode; prefix?: React.ReactNode;
    precision?: number; valueStyle?: React.CSSProperties; className?: string; style?: React.CSSProperties;
  }) {
    const display = precision !== undefined && typeof value === 'number' ? value.toFixed(precision) : value;
    return (
      <div className={cx('flex flex-col gap-1', className)} style={style}>
        <span className="text-body-2-medium text-text-secondary">{title}</span>
        <span className="text-heading-3 font-semibold text-text-primary" style={valueStyle}>{prefix}{display}{suffix}</span>
      </div>
    );
  },
  { Title: ({ children }: any) => <span className="text-body-2-medium text-text-secondary">{children}</span> },
);

/* -------------------------------------------------------------------------- */
/* Descriptions                                                                */
/* -------------------------------------------------------------------------- */

export const Descriptions = Object.assign(
  function Descriptions({ title, column = 3, bordered = true, size, children, className, style }: {
    title?: React.ReactNode; column?: number; bordered?: boolean; size?: string;
    children?: React.ReactNode; className?: string; style?: React.CSSProperties;
  }) {
    const items = React.Children.toArray(children).filter(React.isValidElement) as React.ReactElement<any>[];
    return (
      <div className={cx('flex flex-col gap-3', className)} style={style}>
        {title ? <div className="text-body-large font-semibold text-text-primary">{title}</div> : null}
        <dl
          className={cx('grid gap-px overflow-hidden rounded-2lg', bordered && 'border border-border-button-default bg-border-button-default')}
          style={{ gridTemplateColumns: `repeat(${column}, minmax(0, 1fr))` }}
        >
          {items.map((item, i) => {
            const span = Math.min(Number(item.props.span ?? 1) || 1, column);
            return (
              <div
                key={i}
                className={cx('bg-background-primary-default px-3 py-2', size === 'small' ? 'text-body-2-medium' : 'text-body-medium')}
                style={{ gridColumn: `span ${span}` }}
              >
                <dt className="text-text-secondary">{item.props.label}</dt>
                <dd className="mt-0.5 break-words text-text-primary">{item.props.children}</dd>
              </div>
            );
          })}
        </dl>
      </div>
    );
  },
  { Item: (_props: any) => null },
);

/* -------------------------------------------------------------------------- */
/* Tree / TreeSelect                                                           */
/* -------------------------------------------------------------------------- */

export interface TreeNode {
  key?: string | number;
  title?: React.ReactNode;
  value?: string | number;
  children?: TreeNode[];
  disabled?: boolean;
  selectable?: boolean;
  checkable?: boolean;
  [key: string]: any;
}

function normalizeTree(nodes: TreeNode[]): TreeNode[] {
  return nodes.map((n) => ({
    ...n,
    key: n.key ?? n.value,
    value: n.value ?? n.key,
    children: n.children ? normalizeTree(n.children) : undefined,
  }));
}

function TreeNodeView({
  node, depth, selectedKeys, checkedKeys, onSelect, onCheck, checkable, titleRender,
  fieldNames, defaultExpandAll, showLine,
}: {
  node: any; depth: number; selectedKeys: string[]; checkedKeys: string[];
  onSelect?: (keys: (string | number)[]) => void;
  onCheck?: (keys: (string | number)[]) => void;
  checkable?: boolean; titleRender?: (node: any) => React.ReactNode;
  fieldNames?: { title?: string; key?: string; children?: string };
  defaultExpandAll?: boolean; showLine?: boolean;
}) {
  const keyField = fieldNames?.key ?? 'key';
  const titleField = fieldNames?.title ?? 'title';
  const childrenField = fieldNames?.children ?? 'children';
  const key = String(node[keyField] ?? node.key ?? node.value ?? '');
  const children: any[] = node[childrenField] ?? [];
  const [expanded, setExpanded] = useState(!!defaultExpandAll);
  const isSelected = selectedKeys.includes(key);
  const isChecked = checkedKeys.includes(key);
  const titleNode = titleRender ? titleRender(node) : node[titleField] ?? node.title;

  return (
    <div>
      <div
        className={cx(
          'flex cursor-pointer items-center gap-1.5 rounded-lg px-2 py-1.5 text-body-medium transition-colors hover:bg-background-secondary-hover',
          isSelected && 'bg-button-primary text-text-white',
        )}
        style={{ paddingLeft: depth * 20 + 8 }}
        onClick={() => {
          if (checkable) onCheck?.([key]);
          else onSelect?.([key]);
        }}
      >
        {children.length ? (
          <button
            type="button"
            className="shrink-0 text-text-tertiary"
            onClick={(e) => { e.stopPropagation(); setExpanded((v) => !v); }}
            aria-label={expanded ? '收起' : '展开'}
          >
            <span className={cx('inline-block transition-transform', expanded && 'rotate-90')}>▶</span>
          </button>
        ) : <span className="inline-block w-3" />}
        {checkable ? (
          <BoardCheckbox isSelected={isChecked} onChange={() => { if (checkable) onCheck?.([key]); }} />
        ) : null}
        <span className="min-w-0 flex-1 truncate">{titleNode}</span>
      </div>
      {expanded && children.length ? (
        <div className={cx(showLine && 'ms-4 border-s border-separator-border ps-1')}>
          {children.map((child, i) => (
            <TreeNodeView
              key={String(child[keyField] ?? child.key ?? child.value ?? i)}
              node={child} depth={depth + 1} selectedKeys={selectedKeys} checkedKeys={checkedKeys}
              onSelect={onSelect} onCheck={onCheck} checkable={checkable} titleRender={titleRender}
              fieldNames={fieldNames} defaultExpandAll={defaultExpandAll} showLine={showLine}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
}

export const Tree = forwardRef<HTMLDivElement, {
  treeData?: any[];
  onSelect?: (keys: (string | number)[]) => void;
  onCheck?: (keys: (string | number)[]) => void;
  selectedKeys?: (string | number)[];
  checkedKeys?: (string | number)[] | { checked: (string | number)[] };
  defaultExpandAll?: boolean;
  checkable?: boolean;
  multiple?: boolean;
  blockNode?: boolean;
  height?: number;
  showLine?: boolean;
  fieldNames?: { title?: string; key?: string; children?: string };
  titleRender?: (node: any) => React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
  [key: string]: any;
}>(function Tree({ treeData = [], onSelect, onCheck, selectedKeys, checkedKeys, checkable, className, style, defaultExpandAll, showLine, fieldNames, titleRender }, ref) {
  const checked = Array.isArray(checkedKeys) ? checkedKeys : ((checkedKeys as any)?.checked ?? []);
  const selected = (selectedKeys ?? []).map(String);
  return (
    <div ref={ref} className={cx('max-h-[520px] overflow-auto rounded-2lg', className)} style={style}>
      {treeData.map((node, i) => (
        <TreeNodeView
          key={String(node[fieldNames?.key ?? 'key'] ?? node.key ?? node.value ?? i)}
          node={node} depth={0} selectedKeys={selected} checkedKeys={checked.map(String)}
          onSelect={onSelect} onCheck={onCheck} checkable={checkable} titleRender={titleRender}
          fieldNames={fieldNames} defaultExpandAll={defaultExpandAll} showLine={showLine}
        />
      ))}
      {!treeData.length ? <div className="py-8 text-center text-body-medium text-text-tertiary">暂无数据</div> : null}
    </div>
  );
});

/* TreeSelect: a real hierarchical dropdown (indent + expand/collapse +
   checkbox selection). AntD's TreeSelect shows the department/category tree
   with parent-child levels; flattening it into a plain Select lost that, so we
   render the tree inside a popover instead. */
function TreeSelectNode({
  node, depth, checked, selected, checkable, expandedMap, onToggleExpand,
  onToggleCheck, onSelect, defaultExpandAll, disabled,
}: {
  node: any; depth: number; checked: string[]; selected: string[];
  checkable: boolean; expandedMap: Record<string, boolean>;
  onToggleExpand: (key: string) => void; onToggleCheck: (key: string, on: boolean) => void;
  onSelect?: (key: string) => void; defaultExpandAll: boolean; disabled?: boolean;
}) {
  const key = String(node.value ?? node.key ?? '');
  const children: any[] = node.children ?? [];
  const expanded = expandedMap[key] !== undefined ? expandedMap[key] : !!defaultExpandAll;
  const isChecked = checked.includes(key);
  const isSelected = selected.includes(key);
  const leaf = !children.length;
  return (
    <div>
      <div
        className={cx(
          'flex cursor-pointer items-center gap-1.5 rounded-lg px-2 py-1.5 text-body-medium transition-colors hover:bg-background-secondary-hover',
          isSelected && !checkable && 'bg-button-primary text-text-white',
          disabled && 'cursor-not-allowed opacity-50',
        )}
        style={{ paddingLeft: depth * 18 + 8 }}
        onClick={() => {
          if (disabled) return;
          if (checkable) {
            if (!leaf) onToggleExpand(key);
            onToggleCheck(key, !isChecked);
          } else {
            onSelect?.(key);
          }
        }}
      >
        {!leaf ? (
          <button
            type="button"
            className="shrink-0 text-text-tertiary"
            onClick={(e) => { e.stopPropagation(); onToggleExpand(key); }}
            aria-label={expanded ? '收起' : '展开'}
          >
            <span className={cx('inline-block text-[10px] transition-transform', expanded && 'rotate-90')}>▶</span>
          </button>
        ) : <span className="inline-block w-3.5" />}
        {checkable ? (
          <BoardCheckbox isSelected={isChecked} isDisabled={disabled || node.disabled} onChange={() => {}} />
        ) : null}
        <span className="min-w-0 flex-1 truncate">{node.title ?? String(node.value ?? '')}</span>
      </div>
      {expanded && !leaf ? (
        <div>
          {children.map((child, i) => (
            <TreeSelectNode
              key={`${String(child.value ?? child.key ?? '')}-${i}`}
              node={child} depth={depth + 1} checked={checked} selected={selected}
              checkable={checkable} expandedMap={expandedMap} onToggleExpand={onToggleExpand}
              onToggleCheck={onToggleCheck} onSelect={onSelect}
              defaultExpandAll={defaultExpandAll} disabled={disabled}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
}

const TreeSelectBase = forwardRef<HTMLDivElement, {
  treeData?: TreeNode[];
  value?: string | number | (string | number)[];
  onChange?: (value: any, labelList?: any[], extra?: any) => void;
  placeholder?: string;
  multiple?: boolean;
  treeCheckable?: boolean;
  showSearch?: boolean;
  disabled?: boolean;
  allowClear?: boolean;
  maxTagCount?: number;
  treeDefaultExpandAll?: boolean;
  treeExpandedKeys?: (string | number)[];
  onTreeExpand?: (keys: (string | number)[]) => void;
  className?: string;
  style?: React.CSSProperties;
  id?: string;
  onBlur?: () => void;
  filterTreeNode?: any;
  popupMatchSelectWidth?: boolean;
  getPopupContainer?: any;
  [key: string]: any;
}>(function TreeSelect({
  treeData = [], value, onChange, placeholder, multiple, treeCheckable, disabled,
  allowClear, className, style, id, onBlur, treeDefaultExpandAll, showSearch, maxTagCount,
}, ref) {
  const data = useMemo(() => normalizeTree(treeData), [treeData]);
  const flat = useMemo<TreeNode[]>(() => {
    const result: TreeNode[] = [];
    const walk = (nodes: TreeNode[]) => nodes.forEach((n) => { result.push(n); if (n.children) walk(n.children); });
    walk(data);
    return result;
  }, [data]);
  const isMultiple = multiple || treeCheckable;
  const arr = Array.isArray(value) ? value.map(String) : value !== undefined && value !== null ? [String(value)] : [];

  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [expandedMap, setExpandedMap] = useState<Record<string, boolean>>({});
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const rect = useDropdownPortal(open, triggerRef);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      const t = e.target as Node;
      if (rootRef.current?.contains(t) || panelRef.current?.contains(t)) return;
      setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);

  const emit = (keys: string[]) => {
    const values = keys.map((k) => flat.find((n) => String(n.value) === k)?.value ?? k);
    if (isMultiple) onChange?.(values);
    else onChange?.(values[0]);
  };
  const toggleCheck = (key: string, on: boolean) => {
    const next = on ? (arr.includes(key) ? arr : [...arr, key]) : arr.filter((k) => k !== key);
    emit(next);
  };
  const labels = flat
    .filter((n) => arr.includes(String(n.value)))
    .map((n) => String(n.title ?? n.value));

  // Filter tree while preserving hierarchy: keep a node if it or any descendant matches.
  const filterTree = (nodes: TreeNode[]): TreeNode[] => nodes.reduce<TreeNode[]>((acc, n) => {
    const kids = n.children ? filterTree(n.children) : [];
    const match = String(n.title ?? n.value).toLowerCase().includes(query.toLowerCase());
    if (match || kids.length) acc.push({ ...n, children: kids.length ? kids : n.children && match ? n.children : kids });
    return acc;
  }, []);
  const shownTree = query ? filterTree(data) : data;

  return (
    <div ref={ref} id={id} className={cx('relative', className)} style={style}>
      <div ref={rootRef}>
        <button
          ref={triggerRef}
          type="button"
          disabled={disabled}
          className={cx(
            'flex min-h-9 w-full items-center justify-between gap-1.5 rounded-2lg border border-border-button-default bg-background-primary-default px-2.5 py-2 text-start text-body-medium text-text-primary shadow-xs hover:bg-background-primary-hover',
            disabled && 'cursor-not-allowed bg-background-primary-disabled text-text-tertiary',
          )}
          onClick={() => setOpen((o) => !o)}
        >
          <span className="min-w-0 flex-1 truncate">
            {labels.length
              ? (labels.length > (maxTagCount ?? 3) ? `${labels.slice(0, maxTagCount ?? 3).join('、')} +${labels.length - (maxTagCount ?? 3)}` : labels.join('、'))
              : <span className="text-text-tertiary">{placeholder ?? '请选择'}</span>}
          </span>
          <span className="shrink-0 text-text-secondary">⌄</span>
        </button>
        {open && rect ? createPortal(
          <div
            ref={panelRef}
            className="fixed z-[2000] max-h-72 min-w-[220px] overflow-y-auto rounded-2lg border border-border-button-default bg-background-primary-default p-2 shadow-lg"
            style={{ top: rect.placeBelow ? rect.top : undefined, bottom: rect.placeBelow ? undefined : rect.top, left: rect.left, width: rect.width }}
          >
            {showSearch ? (
              <BoardInput
                value={query}
                placeholder="搜索…"
                aria-label="搜索选项"
                onChange={(v: string) => setQuery(v)}
                size="small"
                className="mb-2"
              />
            ) : null}
            {allowClear ? (
              <button
                type="button"
                className="mb-1 w-full rounded-lg px-2 py-1.5 text-start text-body-medium text-text-tertiary hover:bg-background-secondary-hover"
                onClick={() => { emit([]); setOpen(false); }}
              >清空选择</button>
            ) : null}
            <div className="flex flex-col gap-0.5">
              {shownTree.map((node, i) => (
                <TreeSelectNode
                  key={`${String(node.value ?? node.key ?? '')}-${i}`}
                  node={node} depth={0} checked={arr} selected={arr} checkable={isMultiple}
                  expandedMap={expandedMap}
                  onToggleExpand={(k) => setExpandedMap((m) => ({ ...m, [k]: !(m[k] !== undefined ? m[k] : !!treeDefaultExpandAll) }))}
                  onToggleCheck={toggleCheck}
                  onSelect={(k) => { emit([k]); setOpen(false); }}
                  defaultExpandAll={!!treeDefaultExpandAll}
                  disabled={disabled}
                />
              ))}
              {!shownTree.length ? <div className="py-6 text-center text-body-medium text-text-tertiary">暂无数据</div> : null}
            </div>
          </div>, document.body
        ) : null}
      </div>
    </div>
  );
});

export const TreeSelect = Object.assign(TreeSelectBase, {
  SHOW_CHILD: 'SHOW_CHILD',
  SHOW_ALL: 'SHOW_ALL',
  SHOW_PARENT: 'SHOW_PARENT',
});

/* -------------------------------------------------------------------------- */
/* Checkbox / Radio / Switch                                                   */
/* -------------------------------------------------------------------------- */

export function Checkbox({ checked, defaultChecked, onChange, children, disabled, indeterminate, className, style, value }: {
  checked?: boolean; defaultChecked?: boolean; onChange?: (e: { target: { checked: boolean } }) => void;
  children?: React.ReactNode; disabled?: boolean; indeterminate?: boolean; className?: string;
  style?: React.CSSProperties; value?: any;
}) {
  const [internal, setInternal] = useState(!!defaultChecked);
  const current = checked ?? internal;
  return (
    <BoardCheckbox
      isSelected={current}
      isIndeterminate={indeterminate}
      isDisabled={disabled}
      className={className}
      style={style}
      onChange={(next: boolean) => {
        if (checked === undefined) setInternal(next);
        onChange?.({ target: { checked: next } });
      }}
    >
      {children}
    </BoardCheckbox>
  );
}

export const Radio = Object.assign(
  function Radio({ checked, onChange, children, disabled, value, className }: {
    checked?: boolean; onChange?: (e: any) => void; children?: React.ReactNode;
    disabled?: boolean; value?: any; className?: string;
  }) {
    return (
      <label className={cx('inline-flex cursor-pointer items-center gap-2 text-body-medium', className)}>
        <input
          type="radio"
          checked={checked}
          disabled={disabled}
          value={value}
          onChange={(e) => onChange?.(e)}
          className="accent-button-primary"
        />
        {children}
      </label>
    );
  },
  {
    Group: ({ children, value, onChange, className, style }: {
      children?: React.ReactNode; value?: any; onChange?: (e: any) => void; className?: string; style?: React.CSSProperties;
    }) => (
      <div className={cx('flex flex-wrap items-center gap-4', className)} style={style}>
        {React.Children.map(children, (child) =>
          React.isValidElement(child)
            ? React.cloneElement(child as React.ReactElement<any>, {
                checked: (child.props as any).value === value,
                onChange: (e: any) => onChange?.({ target: { value: (child.props as any).value } }),
              })
            : child,
        )}
      </div>
    ),
    Button: ({ children, value, checked, onChange, className }: any) => (
      <BoardButton variant={checked ? 'primary' : 'secondary'} size="small" onClick={() => onChange?.({ target: { value } })} className={className}>
        {children}
      </BoardButton>
    ),
  },
);

export function Switch({ checked, defaultChecked, onChange, disabled, checkedChildren, unCheckedChildren, className, size }: {
  checked?: boolean; defaultChecked?: boolean; onChange?: (checked: boolean, event?: any) => void;
  disabled?: boolean; checkedChildren?: React.ReactNode; unCheckedChildren?: React.ReactNode;
  className?: string; size?: string;
}) {
  const [internal, setInternal] = useState(!!defaultChecked);
  const current = checked ?? internal;
  return (
    <BoardSwitch
      isSelected={current}
      isDisabled={disabled}
      size={size === 'small' ? 'sm' : 'md'}
      className={className}
      onChange={(next: boolean) => {
        if (checked === undefined) setInternal(next);
        onChange?.(next);
      }}
    >
      {current ? checkedChildren : unCheckedChildren}
    </BoardSwitch>
  );
}

/* -------------------------------------------------------------------------- */
/* DatePicker                                                                  */
/* -------------------------------------------------------------------------- */

export interface DatePickerProps {
  value?: string | Date | dayjs.Dayjs | null;
  defaultValue?: string | Date | dayjs.Dayjs;
  onChange?: (date: dayjs.Dayjs | null, dateString: string) => void;
  placeholder?: string;
  disabled?: boolean;
  format?: string;
  showTime?: boolean;
  className?: string;
  style?: React.CSSProperties;
  id?: string;
  [key: string]: any;
}

const DatePickerBase = forwardRef<HTMLDivElement, DatePickerProps>(function DatePicker(
  { value, defaultValue, onChange, placeholder, disabled, className, style, id },
  ref,
) {
  const toInput = (v: any) => {
    if (!v) return '';
    if (dayjs.isDayjs(v)) return v.format('YYYY-MM-DD');
    if (v instanceof Date) return dayjs(v).format('YYYY-MM-DD');
    const s = String(v);
    return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : (dayjs(s).isValid() ? dayjs(s).format('YYYY-MM-DD') : '');
  };
  const [internal, setInternal] = useState(toInput(defaultValue));
  const current = value !== undefined ? toInput(value) : internal;
  return (
    <div ref={ref} id={id} className={cx('w-full', className)} style={style}>
      <BoardTextField aria-label={placeholder ?? '选择日期'}>
        <InputBase
          type="date"
          value={current}
          isDisabled={disabled}
          placeholder={placeholder}
          onChange={(e: any) => {
            const raw = String(e?.target?.value ?? e ?? '');
            if (value === undefined) setInternal(raw);
            const d = raw ? dayjs(raw) : null;
            onChange?.(d, raw);
          }}
        />
      </BoardTextField>
    </div>
  );
});

const RangePicker = forwardRef<HTMLDivElement, any>(function RangePicker(
  { value, defaultValue, onChange, placeholder, disabled, showTime, format, style, className, disabledDate, ...rest },
  ref,
) {
  const [start, setStart] = useState<dayjs.Dayjs | null>(
    defaultValue?.[0] ? (dayjs.isDayjs(defaultValue[0]) ? defaultValue[0] : dayjs(defaultValue[0])) : null,
  );
  const [end, setEnd] = useState<dayjs.Dayjs | null>(
    defaultValue?.[1] ? (dayjs.isDayjs(defaultValue[1]) ? defaultValue[1] : dayjs(defaultValue[1])) : null,
  );
  const [text, setText] = useState({
    start: start ? start.format(showTime ? 'YYYY-MM-DD HH:mm' : 'YYYY-MM-DD') : '',
    end: end ? end.format(showTime ? 'YYYY-MM-DD HH:mm' : 'YYYY-MM-DD') : '',
  });
  const emit = (s: dayjs.Dayjs | null, e: dayjs.Dayjs | null) => {
    onChange?.([s, e], [s ? s.format(format ?? 'YYYY-MM-DD HH:mm:ss') : '', e ? e.format(format ?? 'YYYY-MM-DD HH:mm:ss') : '']);
  };
  const parseInput = (raw: string, which: 'start' | 'end') => {
    setText((t) => ({ ...t, [which]: raw }));
    const parsed = dayjs(raw, ['YYYY-MM-DD HH:mm', 'YYYY-MM-DD'], true);
    if (!parsed.isValid()) return;
    if (disabledDate?.(parsed)) return;
    if (which === 'start') { setStart(parsed); emit(parsed, end); }
    else { setEnd(parsed); emit(start, parsed); }
  };
  return (
    <div ref={ref} className={cx('flex items-center gap-2', className)} style={style}>
      <BoardTextField aria-label={placeholder?.[0] ?? '开始日期'}>
        <InputBase
          type={showTime ? 'datetime-local' : 'date'}
          value={text.start}
          isDisabled={disabled}
          placeholder={placeholder?.[0] ?? '开始日期'}
          onChange={(e: any) => parseInput(String(e.target?.value ?? e ?? ''), 'start')}
        />
      </BoardTextField>
      <span className="text-text-tertiary">至</span>
      <BoardTextField aria-label={placeholder?.[1] ?? '结束日期'}>
        <InputBase
          type={showTime ? 'datetime-local' : 'date'}
          value={text.end}
          isDisabled={disabled}
          placeholder={placeholder?.[1] ?? '结束日期'}
          onChange={(e: any) => parseInput(String(e.target?.value ?? e ?? ''), 'end')}
        />
      </BoardTextField>
    </div>
  );
});

export const DatePicker = Object.assign(DatePickerBase, { RangePicker });

/* -------------------------------------------------------------------------- */
/* Misc UI primitives                                                          */
/* -------------------------------------------------------------------------- */

export function Tooltip({ title, children, placement, color, open, trigger, mouseEnterDelay, className }: {
  title?: React.ReactNode; children?: React.ReactNode; placement?: string; color?: string;
  open?: boolean; trigger?: string; mouseEnterDelay?: number; className?: string;
}) {
  if (!title) return <>{children}</>;
  return (
    <TooltipTrigger delay={mouseEnterDelay ? mouseEnterDelay * 1000 : 0}>
      <span className="inline-flex">{children}</span>
      <BoardTooltip placement={placement as any} className={className}>{title}</BoardTooltip>
    </TooltipTrigger>
  );
}

export function Spin({ spinning = true, tip, size, children, className }: {
  spinning?: boolean; tip?: React.ReactNode; size?: string; children?: React.ReactNode; className?: string;
}) {
  if (!spinning) return <>{children}</>;
  return (
    <div className={cx('inline-flex flex-col items-center justify-center gap-2', className)}>
      <Spinner size={size === 'large' ? 'lg' : size === 'small' ? 'sm' : 'md'} />
      {tip ? <span className="text-body-2-medium text-text-secondary">{tip}</span> : null}
    </div>
  );
}

export function Empty({ description, image, className }: { description?: React.ReactNode; image?: React.ReactNode; className?: string }) {
  return (
    <div className={cx('flex flex-col items-center justify-center gap-2 py-12 text-text-tertiary', className)}>
      {image ?? <div className="text-4xl">◻</div>}
      <span className="text-body-medium">{description ?? '暂无数据'}</span>
    </div>
  );
}

export function Result({ status, title, subTitle, extra, className }: {
  status?: 'success' | 'error' | 'warning' | 'info' | '403' | '404' | '500';
  title?: React.ReactNode; subTitle?: React.ReactNode; extra?: React.ReactNode; className?: string;
}) {
  const glyph = status === 'success' ? '✓' : status === 'error' || status === '500' ? '✕' : status === 'warning' || status === '403' ? '!' : status === '404' ? '?' : 'i';
  return (
    <div className={cx('flex flex-col items-center justify-center gap-3 py-20 text-center', className)}>
      <div className={cx(
        'flex size-16 items-center justify-center rounded-full text-3xl font-semibold',
        status === 'success' ? 'bg-notification-success-background text-notification-success-foreground' : 'bg-notification-error-background text-notification-error-foreground',
      )}>{glyph}</div>
      <div className="text-heading-4 font-semibold text-text-primary">{title}</div>
      {subTitle ? <div className="text-body-medium text-text-secondary">{subTitle}</div> : null}
      {extra ? <div className="mt-2">{extra}</div> : null}
    </div>
  );
}

export function Alert({ type = 'info', message, description, showIcon, action, closable, onClose, className }: {
  type?: 'success' | 'info' | 'warning' | 'error'; message?: React.ReactNode; description?: React.ReactNode;
  showIcon?: boolean; action?: React.ReactNode; closable?: boolean; onClose?: () => void; className?: string;
}) {
  const tone = type === 'error' ? 'error' : type === 'warning' ? 'warning' : type === 'success' ? 'success' : 'info';
  return (
    <div className={cx(
      'flex items-start gap-3 rounded-2lg border px-4 py-3',
      tone === 'error' ? 'border-notification-error-border bg-notification-error-background' :
      tone === 'warning' ? 'border-notification-warning-border bg-notification-warning-background' :
      tone === 'success' ? 'border-notification-success-border bg-notification-success-background' :
      'border-border-button-default bg-background-secondary-default',
      className,
    )}>
      {showIcon ? <StatusDot color={tone === 'success' ? 'green' : tone === 'warning' ? 'yellow' : 'indigo'} /> : null}
      <div className="min-w-0 flex-1">
        <div className="font-medium text-text-primary">{message}</div>
        {description ? <div className="mt-1 text-body-2-medium text-text-secondary">{description}</div> : null}
      </div>
      {action}
      {closable ? <button type="button" aria-label="关闭" onClick={onClose} className="text-text-tertiary">×</button> : null}
    </div>
  );
}

export function Breadcrumb({ items, separator, className }: {
  items?: { title?: React.ReactNode; href?: string }[]; separator?: React.ReactNode; className?: string;
}) {
  return (
    <nav className={cx('flex flex-wrap items-center gap-2 text-body-2-medium text-text-secondary', className)}>
      {items?.map((item, i) => (
        <React.Fragment key={i}>
          {i > 0 ? <span>{separator ?? '/'}</span> : null}
          {item.href ? <a href={item.href} className="hover:text-text-primary">{item.title}</a> : <span>{item.title}</span>}
        </React.Fragment>
      ))}
    </nav>
  );
}

export const BreadcrumbItem = ({ children }: { children?: React.ReactNode }) => <>{children}</>;

export function Dropdown({ menu, children, trigger, placement, disabled, className }: {
  menu?: { items?: any[]; onClick?: (info: { key: string }) => void }; children?: React.ReactNode; trigger?: string; placement?: string;
  disabled?: boolean; className?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  return (
    <div ref={ref} className={cx('relative inline-flex', className)}>
      <span onClick={() => !disabled && setOpen((o) => !o)}>{children}</span>
      {open ? (
        <div className="absolute end-0 top-full z-50 mt-1 min-w-[160px] rounded-2lg border border-border-button-default bg-background-primary-default p-1 shadow-lg">
          {menu?.items?.map((item, i) => {
            if (item.type === 'divider') return <BoardDivider key={i} className="my-1" />;
            return (
              <button
                key={i}
                type="button"
                className={cx(
                  'flex w-full items-center gap-2 rounded-lg px-3 py-2 text-start text-body-medium hover:bg-background-secondary-hover',
                  item.danger && 'text-notification-error-foreground',
                )}
                onClick={() => {
                  setOpen(false);
                  item.onClick?.();
                  if (item.key !== undefined) menu.onClick?.({ key: String(item.key) });
                }}
              >
                {item.icon}{item.label ?? item.children}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

export const DropdownButton = Dropdown;

export function Divider({ orientation, dashed, className, style }: {
  orientation?: 'horizontal' | 'vertical'; dashed?: boolean; className?: string; style?: React.CSSProperties;
}) {
  if (orientation === 'vertical') {
    return <span role="separator" aria-orientation="vertical" className={cx('mx-2 inline-block h-4 w-px bg-separator-border', className)} style={style} />;
  }
  return <BoardDivider className={cx(dashed && 'border-dashed', className)} style={style} />;
}

export function Progress({ percent, status, showInfo, strokeColor, size, className }: {
  percent?: number; status?: 'success' | 'error' | 'active' | 'exception'; showInfo?: boolean;
  strokeColor?: string; size?: string | number; className?: string;
}) {
  return (
    <div className={cx('flex items-center gap-3', className)}>
      <ProgressBar
        value={percent ?? 0}
        aria-label="进度"
        className="min-w-0 flex-1"
        style={strokeColor ? ({ '--progress-fill': strokeColor } as React.CSSProperties) : undefined}
      />
      {showInfo ? <span className="text-body-2-medium text-text-secondary">{percent ?? 0}%</span> : null}
      {status === 'exception' ? <span className="text-notification-error-foreground">!</span> : null}
    </div>
  );
}

export const Tabs = Object.assign(
  function Tabs({ items, children, activeKey, onChange, className, size, tabBarStyle }: {
    items?: { key: string; label: React.ReactNode; children?: React.ReactNode; disabled?: boolean }[];
    children?: React.ReactNode; activeKey?: string; onChange?: (key: string) => void;
    className?: string; size?: string; tabBarStyle?: React.CSSProperties;
  }) {
    const [internal, setInternal] = useState(activeKey ?? items?.[0]?.key);
    const active = activeKey ?? internal;
    const panels = items ?? [];
    return (
      <div className={cx('flex flex-col', className)}>
        <div className="flex gap-1 border-b border-border-button-default" style={tabBarStyle}>
          {panels.map((item) => (
            <button
              key={item.key}
              type="button"
              disabled={item.disabled}
              className={cx(
                'px-4 py-2 text-body-medium',
                active === item.key ? 'border-b-2 border-button-primary font-medium text-text-primary' : 'text-text-secondary hover:text-text-primary',
              )}
              onClick={() => { if (activeKey === undefined) setInternal(item.key); onChange?.(item.key); }}
            >
              {item.label}
            </button>
          ))}
          {children ? (React.Children.toArray(children).filter((c) => React.isValidElement(c) && (c.type as any)?.displayName === 'TabPane') as React.ReactElement<any>[]) : null}
        </div>
        {panels.map((item) => active === item.key ? <div key={item.key} className="py-4">{item.children}</div> : null)}
      </div>
    );
  },
  { TabPane: Object.assign(function TabPane({ children }: any) { return <>{children}</>; }, { displayName: 'TabPane' }) },
);

export const TabPane = Tabs.TabPane;

function UploadInner({ children, onChange, beforeUpload, multiple, accept, fileList, onRemove, showUploadList }: any) {
  return (
    <div>
      {children}
      {showUploadList !== false && fileList?.length ? (
        <div className="mt-2 flex flex-col gap-1">
          {fileList.map((f: any) => (
            <div key={f.uid ?? f.name} className="flex items-center justify-between rounded-lg bg-background-secondary-default px-3 py-1.5 text-body-2-medium">
              <span className="truncate">{f.name}</span>
              <button type="button" onClick={() => onRemove?.(f)} aria-label="移除">×</button>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export const Segmented = ({ options, value, onChange, className }: {
  options?: (string | { label: React.ReactNode; value: any })[];
  value?: any; onChange?: (value: any) => void; className?: string;
}) => (
  <div className={cx('inline-flex rounded-2lg bg-background-secondary-default p-1', className)}>
    {options?.map((opt) => {
      const item = typeof opt === 'string' ? { label: opt, value: opt } : opt;
      return (
        <button
          key={String(item.value)}
          type="button"
          className={cx('rounded-lg px-3 py-1.5 text-body-2-medium', value === item.value ? 'bg-background-primary-default font-medium shadow-xs' : 'text-text-secondary')}
          onClick={() => onChange?.(item.value)}
        >
          {item.label}
        </button>
      );
    })}
  </div>
);

export const Collapse = Object.assign(
  function Collapse({ children, className, defaultActiveKey }: { children?: React.ReactNode; className?: string; defaultActiveKey?: string[] }) {
    return <div className={cx('flex flex-col gap-2', className)}>{children}</div>;
  },
  { Panel: ({ header, children, className }: any) => (
    <details className={cx('rounded-2lg border border-border-button-default bg-background-primary-default p-4', className)}>
      <summary className="cursor-pointer font-medium text-text-primary">{header}</summary>
      <div className="mt-3">{children}</div>
    </details>
  ) },
);

export const Timeline = ({ children, className }: { children?: React.ReactNode; className?: string }) => (
  <div className={cx('flex flex-col gap-4 border-s border-border-button-default ps-4', className)}>{children}</div>
);
Timeline.Item = ({ children, color, dot, label }: any) => (
  <div className="relative">
    <span className="absolute -start-[21px] top-1.5 size-2 rounded-full" style={{ background: color ?? 'var(--color-button-primary)' }}>{dot}</span>
    {label ? <div className="font-medium">{label}</div> : null}
    <div>{children}</div>
  </div>
);

export function ConfigProvider({ children, theme, locale }: any) {
  void theme; void locale;
  return <>{children}</>;
}

export function Typography({ children, className }: { children?: React.ReactNode; className?: string }) {
  return <div className={className}>{children}</div>;
}
Typography.Title = ({ children, level = 4, className }: any) => {
  const tag = `h${level}` as keyof React.JSX.IntrinsicElements;
  return React.createElement(tag, { className: cx('font-semibold text-text-primary', className) }, children);
};
Typography.Text = ({ children, type, className }: any) => (
  <span className={cx(type === 'secondary' && 'text-text-secondary', className)}>{children}</span>
);

/* -------------------------------------------------------------------------- */
/* AntD compatibility extras                                                   */
/* -------------------------------------------------------------------------- */

export const theme = {
  useToken: () => ({
    token: {
      colorPrimary: '#1B5FAE',
      colorText: '#1f1f1f',
      colorTextSecondary: '#828282',
      colorBorder: '#e0e0e0',
      colorBgContainer: '#ffffff',
      colorBgLayout: '#f5f7fa',
      colorSuccess: '#27AE60',
      colorWarning: '#F2994A',
      colorError: '#EB5757',
      borderRadius: 8,
      fontSize: 14,
    },
  }),
};

export function Pagination({ current = 1, pageSize = 10, total = 0, showSizeChanger, showTotal, onChange, onShowSizeChange, className, size }: {
  current?: number; pageSize?: number; total?: number; showSizeChanger?: boolean;
  showTotal?: (total: number, range: [number, number]) => React.ReactNode;
  onChange?: (page: number, pageSize: number) => void;
  onShowSizeChange?: (current: number, size: number) => void;
  className?: string; size?: string;
}) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const [currentSize, setCurrentSize] = useState(pageSize);
  return (
    <div className={cx('flex flex-wrap items-center justify-end gap-2', className)}>
      {showTotal ? <span className="text-body-2-medium text-text-secondary">{showTotal(total, [(current - 1) * currentSize + 1, Math.min(current * currentSize, total)])}</span> : null}
      {showSizeChanger ? (
        <BoardSelect
          aria-label="每页条数"
          selectedKey={String(currentSize)}
          onSelectionChange={(key: any) => {
            const n = Number(key);
            setCurrentSize(n);
            onShowSizeChange?.(current, n);
            onChange?.(1, n);
          }}
          size="sm"
          className="w-24"
        >
          {[10, 20, 50, 100].map((n) => <SelectItem key={n} id={String(n)} textValue={`${n} 条/页`}>{n} 条/页</SelectItem>)}
        </BoardSelect>
      ) : null}
      <BoardButton variant="secondary" size="xs" disabled={current <= 1} onClick={() => onChange?.(current - 1, currentSize)}>上一页</BoardButton>
      <span className="text-body-2-medium text-text-secondary">{current} / {totalPages}</span>
      <BoardButton variant="secondary" size="xs" disabled={current >= totalPages} onClick={() => onChange?.(current + 1, currentSize)}>下一页</BoardButton>
    </div>
  );
}

// Allow `Upload.LIST_IGNORE` usage without changing business code.
export const Upload = Object.assign(
  UploadInner,
  {
    LIST_IGNORE: Symbol('LIST_IGNORE'),
    Dragger: ({ children, className, ...rest }: any) => <div className={className}><UploadInner {...rest}>{children}</UploadInner></div>,
  },
);

export type UploadFile = {
  uid?: string;
  name?: string;
  status?: 'uploading' | 'done' | 'error' | 'removed';
  url?: string;
  percent?: number;
  response?: any;
  [key: string]: any;
};
export type UploadProps = Record<string, any>;
export type MenuProps = {
  items?: Array<{ key?: string; label?: React.ReactNode; icon?: React.ReactNode; danger?: boolean; onClick?: () => void; children?: any[]; type?: 'divider' }>;
  onClick?: (info: { key: string }) => void;
  selectedKeys?: string[];
  defaultSelectedKeys?: string[];
  defaultOpenKeys?: string[];
  openKeys?: string[];
  mode?: string;
  theme?: string;
  style?: React.CSSProperties;
  className?: string;
};

export { FileUpload as BoardFileUpload };
export { CHIP_COLORS };
