import React, {
  forwardRef,
  useEffect,
  useId,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type HTMLAttributes,
  type InputHTMLAttributes,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
  type SelectHTMLAttributes,
} from 'react';
import styles from './primitives.module.css';

export type ControlSize = 'sm' | 'md' | 'lg';
export type ComponentTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger';

const cx = (...values: Array<string | false | null | undefined>) => values.filter(Boolean).join(' ');
const generatedId = (value: string) => value.replace(/:/g, '');

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: ControlSize;
  loading?: boolean;
  fullWidth?: boolean;
  leadingIcon?: ReactNode;
  trailingIcon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button({
  variant = 'secondary',
  size = 'md',
  loading = false,
  fullWidth = false,
  leadingIcon,
  trailingIcon,
  disabled,
  className,
  children,
  type = 'button',
  ...props
}, ref) {
  return <button
    {...props}
    ref={ref}
    type={type}
    className={cx(styles.button, styles[`button_${variant}`], styles[`size_${size}`], fullWidth && styles.fullWidth, className)}
    disabled={disabled || loading}
    aria-busy={loading || undefined}
  >
    {loading && <span className={styles.spinner} aria-hidden="true" />}
    {!loading && leadingIcon && <span className={styles.buttonIcon} aria-hidden="true">{leadingIcon}</span>}
    <span>{children}</span>
    {!loading && trailingIcon && <span className={styles.buttonIcon} aria-hidden="true">{trailingIcon}</span>}
  </button>;
});

export interface IconButtonProps extends Omit<ButtonProps, 'children'> {
  label: string;
  icon: ReactNode;
}

export function IconButton({ label, icon, title, ...props }: IconButtonProps) {
  return <Button {...props} className={cx(styles.iconButton, props.className)} aria-label={label} title={title || label}>{icon}</Button>;
}

export interface TextInputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'size' | 'type'> {
  label?: string;
  hint?: string;
  error?: string;
  size?: ControlSize;
  inputType?: InputHTMLAttributes<HTMLInputElement>['type'];
  leading?: ReactNode;
  trailing?: ReactNode;
  fieldClassName?: string;
}

export const TextInput = forwardRef<HTMLInputElement, TextInputProps>(function TextInput({
  id,
  label,
  hint,
  error,
  size = 'md',
  inputType = 'text',
  leading,
  trailing,
  fieldClassName,
  className,
  disabled,
  ...props
}, ref) {
  const autoId = useId();
  const inputId = id || generatedId(autoId);
  const hintId = hint ? `${inputId}-hint` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  const describedBy = [props['aria-describedby'], hintId, errorId].filter(Boolean).join(' ') || undefined;
  return <div className={cx(styles.field, fieldClassName)}>
    {label && <label className={styles.fieldLabel} htmlFor={inputId}>{label}</label>}
    <div className={cx(styles.inputFrame, styles[`size_${size}`], error && styles.invalid, disabled && styles.disabled)}>
      {leading && <span className={styles.inputAdornment} aria-hidden="true">{leading}</span>}
      <input
        {...props}
        ref={ref}
        id={inputId}
        type={inputType}
        className={cx(styles.input, className)}
        disabled={disabled}
        aria-invalid={error ? true : props['aria-invalid']}
        aria-describedby={describedBy}
      />
      {trailing && <span className={styles.inputTrailing}>{trailing}</span>}
    </div>
    {hint && <span className={styles.fieldHint} id={hintId}>{hint}</span>}
    {error && <span className={styles.fieldError} id={errorId} role="alert">{error}</span>}
  </div>;
});

export type NumberInputProps = Omit<TextInputProps, 'inputType'>;
export const NumberInput = forwardRef<HTMLInputElement, NumberInputProps>(function NumberInput(props, ref) {
  return <TextInput {...props} ref={ref} inputType="number" inputMode="decimal" />;
});

export interface SearchInputProps extends Omit<TextInputProps, 'inputType' | 'value' | 'defaultValue' | 'onChange' | 'trailing'> {
  value: string;
  onValueChange: (value: string) => void;
  clearable?: boolean;
}
export const SearchInput = forwardRef<HTMLInputElement, SearchInputProps>(function SearchInput({
  value,
  onValueChange,
  clearable = true,
  ...props
}, ref) {
  return <TextInput
    {...props}
    ref={ref}
    inputType="search"
    value={value}
    onChange={event => onValueChange(event.currentTarget.value)}
    trailing={clearable && value ? <IconButton size="sm" variant="ghost" label="清空搜索" icon="×" onClick={() => onValueChange('')} /> : undefined}
  />;
});

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}
export interface SelectProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, 'size'> {
  label?: string;
  hint?: string;
  error?: string;
  size?: ControlSize;
  options?: SelectOption[];
  placeholder?: string;
  fieldClassName?: string;
}
export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select({
  id,
  label,
  hint,
  error,
  size = 'md',
  options,
  placeholder,
  fieldClassName,
  className,
  children,
  disabled,
  ...props
}, ref) {
  const autoId = useId();
  const selectId = id || generatedId(autoId);
  const hintId = hint ? `${selectId}-hint` : undefined;
  const errorId = error ? `${selectId}-error` : undefined;
  const describedBy = [props['aria-describedby'], hintId, errorId].filter(Boolean).join(' ') || undefined;
  return <div className={cx(styles.field, fieldClassName)}>
    {label && <label className={styles.fieldLabel} htmlFor={selectId}>{label}</label>}
    <div className={cx(styles.selectFrame, styles[`size_${size}`], error && styles.invalid, disabled && styles.disabled)}>
      <select {...props} ref={ref} id={selectId} className={cx(styles.select, className)} disabled={disabled} aria-invalid={error ? true : props['aria-invalid']} aria-describedby={describedBy}>
        {placeholder && <option value="" disabled>{placeholder}</option>}
        {options ? options.map(option => <option key={option.value} value={option.value} disabled={option.disabled}>{option.label}</option>) : children}
      </select>
      <span className={styles.selectChevron} aria-hidden="true">⌄</span>
    </div>
    {hint && <span className={styles.fieldHint} id={hintId}>{hint}</span>}
    {error && <span className={styles.fieldError} id={errorId} role="alert">{error}</span>}
  </div>;
});

export interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'size'> {
  label: ReactNode;
  description?: string;
  size?: ControlSize;
}
export function Checkbox({ label, description, size = 'md', className, id, ...props }: CheckboxProps) {
  const autoId = useId();
  const inputId = id || generatedId(autoId);
  return <label className={cx(styles.choice, styles[`choice_${size}`], props.disabled && styles.disabled, className)} htmlFor={inputId}>
    <input {...props} id={inputId} type="checkbox" className={styles.choiceInput} />
    <span className={styles.checkboxMark} aria-hidden="true" />
    <span className={styles.choiceCopy}><span>{label}</span>{description && <small>{description}</small>}</span>
  </label>;
}

export interface RadioOption {
  value: string;
  label: ReactNode;
  description?: string;
  disabled?: boolean;
}
export interface RadioGroupProps {
  label: string;
  name: string;
  options: RadioOption[];
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  direction?: 'horizontal' | 'vertical';
  disabled?: boolean;
  size?: ControlSize;
}
export function RadioGroup({ label, name, options, value, defaultValue, onValueChange, direction = 'vertical', disabled, size = 'md' }: RadioGroupProps) {
  const [internal, setInternal] = useState(defaultValue ?? options[0]?.value ?? '');
  const selected = value ?? internal;
  const groupId = generatedId(useId());
  const update = (next: string) => {
    if (value === undefined) setInternal(next);
    onValueChange?.(next);
  };
  return <fieldset className={styles.radioGroup} disabled={disabled}>
    <legend className={styles.fieldLabel}>{label}</legend>
    <div className={cx(styles.radioOptions, direction === 'horizontal' && styles.radioHorizontal)}>
      {options.map((option, index) => {
        const optionId = `${groupId}-${index}`;
        return <label key={option.value} htmlFor={optionId} className={cx(styles.choice, styles[`choice_${size}`], (disabled || option.disabled) && styles.disabled)}>
          <input id={optionId} className={styles.choiceInput} type="radio" name={name} value={option.value} checked={selected === option.value} disabled={disabled || option.disabled} onChange={() => update(option.value)} />
          <span className={styles.radioMark} aria-hidden="true" />
          <span className={styles.choiceCopy}><span>{option.label}</span>{option.description && <small>{option.description}</small>}</span>
        </label>;
      })}
    </div>
  </fieldset>;
}

export interface SwitchProps {
  label: ReactNode;
  description?: string;
  checked?: boolean;
  defaultChecked?: boolean;
  onCheckedChange?: (checked: boolean) => void;
  disabled?: boolean;
  size?: ControlSize;
}
export function Switch({ label, description, checked, defaultChecked = false, onCheckedChange, disabled, size = 'md' }: SwitchProps) {
  const [internal, setInternal] = useState(defaultChecked);
  const active = checked ?? internal;
  const id = generatedId(useId());
  const toggle = () => {
    if (disabled) return;
    if (checked === undefined) setInternal(!active);
    onCheckedChange?.(!active);
  };
  return <div className={cx(styles.switchRow, disabled && styles.disabled)}>
    <button type="button" role="switch" aria-checked={active} aria-labelledby={`${id}-label`} aria-describedby={description ? `${id}-description` : undefined} disabled={disabled} className={cx(styles.switch, styles[`switch_${size}`], active && styles.switchOn)} onClick={toggle}>
      <span className={styles.switchThumb} />
    </button>
    <span className={styles.choiceCopy}><span id={`${id}-label`}>{label}</span>{description && <small id={`${id}-description`}>{description}</small>}</span>
  </div>;
}

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: ComponentTone;
  size?: 'sm' | 'md';
  dot?: boolean;
}
export function Badge({ tone = 'neutral', size = 'sm', dot = false, className, children, ...props }: BadgeProps) {
  return <span {...props} className={cx(styles.badge, styles[`tone_${tone}`], styles[`badge_${size}`], className)}>
    {dot && <span className={styles.badgeDot} aria-hidden="true" />}
    {children}
  </span>;
}

export interface TagProps extends HTMLAttributes<HTMLSpanElement> {
  onRemove?: () => void;
  removeLabel?: string;
}
export function Tag({ children, onRemove, removeLabel = '移除标签', className, ...props }: TagProps) {
  return <span {...props} className={cx(styles.tag, className)}>
    <span>{children}</span>
    {onRemove && <button type="button" className={styles.tagRemove} aria-label={removeLabel} onClick={onRemove}>×</button>}
  </span>;
}

export interface TabItem {
  value: string;
  label: ReactNode;
  disabled?: boolean;
}
export interface TabsProps {
  id?: string;
  items: TabItem[];
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  ariaLabel: string;
  orientation?: 'horizontal' | 'vertical';
  size?: ControlSize;
}
export function Tabs({ id, items, value, defaultValue, onValueChange, ariaLabel, orientation = 'horizontal', size = 'md' }: TabsProps) {
  const [internal, setInternal] = useState(defaultValue ?? value ?? items.find(item => !item.disabled)?.value ?? '');
  const selected = value ?? internal;
  const refs = useRef<Array<HTMLButtonElement | null>>([]);
  const autoId = generatedId(useId());
  const baseId = id || autoId;
  const activate = (next: string) => {
    if (value === undefined) setInternal(next);
    onValueChange?.(next);
  };
  const onKeyDown = (event: ReactKeyboardEvent<HTMLButtonElement>, index: number) => {
    const key = orientation === 'horizontal' ? ['ArrowRight', 'ArrowLeft'] : ['ArrowDown', 'ArrowUp'];
    let next = index;
    let direction = 1;
    if (event.key === key[0]) next = (index + 1) % items.length;
    else if (event.key === key[1]) { next = (index - 1 + items.length) % items.length; direction = -1; }
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') { next = items.length - 1; direction = -1; }
    else return;
    event.preventDefault();
    for (let step = 0; step < items.length && items[next]?.disabled; step++) next = (next + direction + items.length) % items.length;
    if (!items[next]?.disabled) {
      refs.current[next]?.focus();
      activate(items[next].value);
    }
  };
  return <div className={cx(styles.tabs, styles[`tabs_${orientation}`])} role="tablist" aria-label={ariaLabel} aria-orientation={orientation}>
    {items.map((item, index) => <button
      key={item.value}
      ref={node => { refs.current[index] = node; }}
      type="button"
      role="tab"
      id={`${baseId}-tab-${index}`}
      aria-selected={selected === item.value}
      aria-controls={`${baseId}-panel-${index}`}
      tabIndex={selected === item.value ? 0 : -1}
      disabled={item.disabled}
      className={cx(styles.tab, styles[`tab_${size}`], selected === item.value && styles.tabActive)}
      onClick={() => activate(item.value)}
      onKeyDown={event => onKeyDown(event, index)}
    >{item.label}</button>)}
  </div>;
}

export interface TabPanelProps extends HTMLAttributes<HTMLDivElement> {
  labelledBy: string;
  active: boolean;
}
export function TabPanel({ labelledBy, active, className, ...props }: TabPanelProps) {
  return <div {...props} role="tabpanel" aria-labelledby={labelledBy} tabIndex={0} hidden={!active} className={cx(styles.tabPanel, className)} />;
}

export interface TooltipProps {
  content: ReactNode;
  children: ReactNode;
  placement?: 'top' | 'bottom' | 'left' | 'right';
}
export function Tooltip({ content, children, placement = 'top' }: TooltipProps) {
  const tooltipId = generatedId(useId());
  const childDescription = React.isValidElement(children)
    ? (children.props as { 'aria-describedby'?: string })['aria-describedby']
    : undefined;
  const describedBy = [childDescription, tooltipId].filter(Boolean).join(' ');
  const target = React.isValidElement(children)
    ? React.cloneElement(children as React.ReactElement<{ 'aria-describedby'?: string }>, { 'aria-describedby': describedBy })
    : <span tabIndex={0} aria-describedby={describedBy}>{children}</span>;
  return <span className={cx(styles.tooltip, styles[`tooltip_${placement}`])}>
    <span className={styles.tooltipTarget}>{target}</span>
    <span className={styles.tooltipContent} role="tooltip" id={tooltipId}>{content}</span>
  </span>;
}

export interface PopoverProps {
  trigger: ReactNode;
  children: ReactNode;
  label: string;
  align?: 'start' | 'end';
}
export function Popover({ trigger, children, label, align = 'start' }: PopoverProps) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = generatedId(useId());
  useEffect(() => {
    if (!open) return;
    panelRef.current?.querySelector<HTMLElement>('button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex="0"]')?.focus();
    const onPointerDown = (event: PointerEvent) => {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);
  return <div className={styles.popoverRoot} ref={root}>
    <button ref={triggerRef} type="button" className={styles.popoverTrigger} aria-haspopup="dialog" aria-controls={panelId} aria-expanded={open} onClick={() => setOpen(value => !value)}>{trigger}</button>
    {open && <div ref={panelRef} id={panelId} className={cx(styles.popoverPanel, align === 'end' && styles.popoverEnd)} role="dialog" aria-label={label}>{children}</div>}
  </div>;
}

export interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
  size?: 'sm' | 'md' | 'lg';
  closeOnBackdrop?: boolean;
  variant?: 'dialog' | 'drawer';
  side?: 'left' | 'right';
}
export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  size = 'md',
  closeOnBackdrop = true,
  variant = 'dialog',
  side = 'right',
}: DialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const id = generatedId(useId());
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    else if (!open && dialog.open) dialog.close();
  }, [open]);
  const close = () => onOpenChange(false);
  return <dialog
    ref={dialogRef}
    className={cx(styles.dialog, styles[`dialog_${size}`], variant === 'drawer' && styles.drawer, side === 'left' && styles.drawerLeft)}
    aria-labelledby={`${id}-title`}
    aria-describedby={description ? `${id}-description` : undefined}
    onCancel={event => { event.preventDefault(); close(); }}
    onClose={() => { if (open) close(); }}
    onClick={event => { if (closeOnBackdrop && event.target === dialogRef.current) close(); }}
  >
    <div className={styles.dialogSurface}>
      <header className={styles.dialogHeader}>
        <div><h2 id={`${id}-title`}>{title}</h2>{description && <p id={`${id}-description`}>{description}</p>}</div>
        <IconButton label="关闭弹窗" icon="×" size="sm" variant="ghost" onClick={close} />
      </header>
      <div className={styles.dialogBody}>{children}</div>
      {footer && <footer className={styles.dialogFooter}>{footer}</footer>}
    </div>
  </dialog>;
}
export function Drawer(props: Omit<DialogProps, 'variant'> & { side?: 'left' | 'right' }) {
  return <Dialog {...props} variant="drawer" />;
}
