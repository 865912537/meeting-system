/**
 * AntD-compatible Form layer rendered with BoardUI field primitives.
 * Implements the subset of the AntD Form API used by the meeting system:
 *   Form.useForm() -> [form]
 *   form.setFieldsValue / resetFields / validateFields / getFieldsValue
 *   <Form form layout preserve initialValues onFinish>
 *   <Form.Item name label rules extra noStyle shouldUpdate dependencies>
 */
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from 'react';
import { Label } from '@/components/base/input/label';
import { HintText, hintTextClassName } from '@/components/base/input/hint-text';
import { cx } from '@/utils/cx';

type Rule = {
  required?: boolean;
  message?: string;
  pattern?: RegExp;
  min?: number;
  max?: number;
  validator?: (_rule: Rule, value: unknown) => Promise<void> | void;
  whitespace?: boolean;
  type?: string;
  [key: string]: unknown;
};

// Use `any` for values so business code can consume form values with concrete
// types, matching AntD's FormInstance generic ergonomics.
export interface FormInstance {
  setFieldsValue: (values: any) => void;
  resetFields: (names?: string[]) => void;
  validateFields: (names?: string[]) => Promise<any>;
  getFieldsValue: (names?: string[] | boolean) => any;
  setFieldValue: (name: string, value: any) => void;
  getFieldValue: (name: string) => any;
  isFieldsTouched: () => boolean;
  submit: () => void;
}

interface FormItemMeta {
  name?: string;
  rules?: Rule[];
  label?: React.ReactNode;
}

interface FormContextValue {
  values: Record<string, unknown>;
  initialValues: Record<string, unknown>;
  errors: Record<string, string>;
  touched: Record<string, boolean>;
  items: Map<string, FormItemMeta>;
  setValue: (name: string, value: unknown) => void;
  register: (name: string, meta: FormItemMeta) => void;
  unregister: (name: string) => void;
  setErrors: (errors: Record<string, string>) => void;
  reset: (names?: string[]) => void;
}

const FormContext = createContext<FormContextValue | null>(null);

function useFormInstance(): FormInstance {
  const valuesRef = useRef<Record<string, unknown>>({});
  const initialRef = useRef<Record<string, unknown>>({});
  const itemsRef = useRef<Map<string, FormItemMeta>>(new Map());
  const errorsRef = useRef<Record<string, string>>({});
  const touchedRef = useRef<Record<string, boolean>>({});
  const listenersRef = useRef<Set<() => void>>(new Set());
  const [tick, forceUpdate] = useState(0);
  const onFinishRef = useRef<((values: Record<string, unknown>) => void) | null>(null);

  const emit = useCallback(() => {
    listenersRef.current.forEach((fn) => fn());
    forceUpdate((n) => n + 1);
  }, []);

  const validateOne = useCallback(async (name: string, value: unknown, allValues: Record<string, unknown>): Promise<string | null> => {
    const meta = itemsRef.current.get(name);
    const rules = meta?.rules ?? [];
    for (const rule of rules) {
      if (rule.required && (value === undefined || value === null || value === '' || (Array.isArray(value) && value.length === 0))) {
        return rule.message ?? `'${name}' 为必填项`;
      }
      if (rule.whitespace && typeof value === 'string' && !value.trim()) {
        return rule.message ?? `'${name}' 不能为空`;
      }
      if (rule.pattern && value !== undefined && value !== null && value !== '' && !rule.pattern.test(String(value))) {
        return rule.message ?? `'${name}' 格式不正确`;
      }
      if (rule.min !== undefined && typeof value === 'string' && value.length < rule.min) {
        return rule.message ?? `'${name}' 至少 ${rule.min} 个字符`;
      }
      if (rule.max !== undefined && typeof value === 'string' && value.length > rule.max) {
        return rule.message ?? `'${name}' 最多 ${rule.max} 个字符`;
      }
      if (rule.validator) {
        try {
          await rule.validator(rule, value);
        } catch (e: unknown) {
          return (e as Error)?.message ?? rule.message ?? `'${name}' 校验失败`;
        }
      }
    }
    void allValues;
    return null;
  }, []);

  const instance = useMemo<FormInstance>(() => ({
    setFieldsValue: (values) => {
      Object.assign(valuesRef.current, values);
      emit();
    },
    resetFields: (names) => {
      if (names) {
        names.forEach((n) => {
          valuesRef.current[n] = initialRef.current[n];
          delete errorsRef.current[n];
          delete touchedRef.current[n];
        });
      } else {
        valuesRef.current = { ...initialRef.current };
        errorsRef.current = {};
        touchedRef.current = {};
      }
      emit();
    },
    validateFields: async (names) => {
      const target = names ?? Array.from(itemsRef.current.keys());
      const nextErrors: Record<string, string> = {};
      await Promise.all(target.map(async (name) => {
        const err = await validateOne(name, valuesRef.current[name], valuesRef.current);
        if (err) nextErrors[name] = err;
      }));
      errorsRef.current = nextErrors;
      emit();
      if (Object.keys(nextErrors).length > 0) {
        const error = new Error('Validation failed') as Error & { errorFields: unknown[]; values: Record<string, unknown> };
        error.errorFields = Object.entries(nextErrors).map(([name, message]) => ({ name: [name], errors: [message] }));
        error.values = { ...valuesRef.current };
        throw error;
      }
      return { ...valuesRef.current };
    },
    getFieldsValue: (names) => {
      if (!names || names === true) return { ...valuesRef.current };
      const result: Record<string, unknown> = {};
      names.forEach((n) => { result[n] = valuesRef.current[n]; });
      return result;
    },
    setFieldValue: (name, value) => {
      valuesRef.current[name] = value;
      emit();
    },
    getFieldValue: (name) => valuesRef.current[name],
    isFieldsTouched: () => Object.values(touchedRef.current).some(Boolean),
    submit: () => {
      if (onFinishRef.current) onFinishRef.current({ ...valuesRef.current });
    },
  }), [emit, validateOne]);

  const contextValue = useMemo<FormContextValue>(() => ({
    // tick 依赖确保 setFieldsValue/resetFields 后同步刷新，FormItem 读到最新值
    values: { ...valuesRef.current },
    initialValues: initialRef.current,
    errors: { ...errorsRef.current },
    touched: { ...touchedRef.current },
    items: itemsRef.current,
    setValue: (name, value) => {
      valuesRef.current[name] = value;
      touchedRef.current[name] = true;
      if (errorsRef.current[name]) {
        void validateOne(name, value, valuesRef.current).then((err) => {
          if (err) errorsRef.current[name] = err;
          else delete errorsRef.current[name];
          emit();
        });
      }
      emit();
    },
    register: (name, meta) => { itemsRef.current.set(name, meta); },
    unregister: (name) => { itemsRef.current.delete(name); },
    setErrors: (errors) => { errorsRef.current = errors; emit(); },
    reset: (names) => instance.resetFields(names),
  }), [emit, instance, validateOne, tick]);

  // Expose internal hooks via symbol-ish properties for Form component wiring.
  const bound = instance as FormInstance & {
    __ctx: FormContextValue;
    __setInitial: (v: Record<string, unknown>) => void;
    __setOnFinish: (fn: ((values: Record<string, unknown>) => void) | null) => void;
    __subscribe: (fn: () => void) => () => void;
  };
  bound.__ctx = contextValue;
  bound.__setInitial = (v) => { initialRef.current = { ...v }; valuesRef.current = { ...v }; emit(); };
  bound.__setOnFinish = (fn) => { onFinishRef.current = fn; };
  bound.__subscribe = (fn) => {
    listenersRef.current.add(fn);
    return () => listenersRef.current.delete(fn);
  };
  return bound;
}

export function useForm(): [FormInstance] {
  // Hooks must be called unconditionally. Always call useFormInstance(), then
  // return a stable instance via ref so form state survives re-renders.
  const instance = useFormInstance();
  const ref = useRef<FormInstance>(instance);
  return [ref.current];
}

type FormProps = {
  form?: FormInstance;
  initialValues?: any;
  name?: string;
  layout?: 'horizontal' | 'vertical' | 'inline';
  preserve?: boolean;
  disabled?: boolean;
  size?: string;
  autoComplete?: string;
  onFinish?: (values: any) => void;
  onFinishFailed?: (errorInfo: any) => void;
  onValuesChange?: (changed: any, values: any) => void;
  className?: string;
  style?: React.CSSProperties;
  children?: React.ReactNode;
};

export function Form(props: FormProps) {
  const internal = useFormInstance() as FormInstance & { __ctx: FormContextValue };
  const external = props.form as (FormInstance & {
    __ctx?: FormContextValue;
    __setInitial?: (v: Record<string, unknown>) => void;
    __setOnFinish?: (fn: ((values: Record<string, unknown>) => void) | null) => void;
  }) | undefined;
  const form = external ?? internal;
  const ctx = external?.__ctx ?? internal.__ctx;
  const [, setTick] = useState(0);

  React.useEffect(() => {
    const subscribe = (form as FormInstance & { __subscribe?: (fn: () => void) => () => void }).__subscribe;
    if (!subscribe) return;
    return subscribe(() => setTick((n) => n + 1));
  }, [form]);

  React.useEffect(() => {
    const setInitial = (form as FormInstance & { __setInitial?: (v: Record<string, unknown>) => void }).__setInitial;
    setInitial?.(props.initialValues ?? {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  React.useEffect(() => {
    const setOnFinish = (form as FormInstance & { __setOnFinish?: (fn: ((values: Record<string, unknown>) => void) | null) => void }).__setOnFinish;
    setOnFinish?.(props.onFinish ?? null);
  }, [form, props.onFinish]);

  return (
    <FormContext.Provider value={ctx}>
      <form
        className={cx('flex flex-col', props.layout === 'inline' && 'flex-row flex-wrap items-end gap-3', props.className)}
        style={props.style}
        onSubmit={(e) => {
          e.preventDefault();
          void form.validateFields().then((values) => props.onFinish?.(values)).catch(() => {});
        }}
      >
        {props.children}
      </form>
    </FormContext.Provider>
  );
}

type FormItemProps = {
  name?: string | string[];
  label?: React.ReactNode;
  rules?: Rule[];
  extra?: React.ReactNode;
  noStyle?: boolean;
  tooltip?: React.ReactNode;
  valuePropName?: string;
  normalize?: (value: any, prev: any, all: any) => any;
  shouldUpdate?: boolean | ((prev: any, cur: any) => boolean);
  dependencies?: string[];
  className?: string;
  style?: React.CSSProperties;
  labelCol?: { span?: number };
  wrapperCol?: { span?: number };
  children?: React.ReactNode | ((form: FormInstance) => React.ReactNode);
};

function fieldName(name: string | string[] | undefined): string | undefined {
  if (Array.isArray(name)) return name.join('.');
  return name;
}

export function FormItem(props: FormItemProps) {
  const ctx = useContext(FormContext);
  const name = fieldName(props.name);
  const [, setTick] = useState(0);

  React.useEffect(() => {
    if (!ctx || !name) return;
    ctx.register(name, { name, rules: props.rules, label: props.label });
    return () => ctx.unregister(name);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ctx, name]);

  React.useEffect(() => {
    if (!ctx || !name) return;
    ctx.register(name, { name, rules: props.rules, label: props.label });
    setTick((n) => n + 1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.rules]);

  // shouldUpdate render-prop form items
  if (typeof props.children === 'function') {
    const renderForm = ctx ? ({
      getFieldValue: (n: string) => ctx.values[n],
      getFieldsValue: () => ({ ...ctx.values }),
      setFieldsValue: (v: Record<string, unknown>) => Object.entries(v).forEach(([k, val]) => ctx.setValue(k, val)),
      setFieldValue: (n: string, v: unknown) => ctx.setValue(n, v),
      validateFields: async () => ({ ...ctx.values }),
      resetFields: () => ctx.reset(),
    } as unknown as FormInstance) : ({} as FormInstance);
    return <>{props.children(renderForm)}</>;
  }

  if (!ctx || !name) {
    return (
      <div className={cx('form-item flex flex-col gap-1', props.className)} style={props.style}>
        {props.label ? <Label>{props.label}</Label> : null}
        {props.children}
        {props.extra ? <HintText>{props.extra}</HintText> : null}
      </div>
    );
  }

  const value = ctx.values[name];
  const error = ctx.errors[name];
  const child = props.children as React.ReactElement<Record<string, unknown>>;

  let controlled: React.ReactNode = child;
  if (React.isValidElement(child)) {
    const childProps = child.props as Record<string, unknown>;
    const onChange = childProps.onChange as ((...args: unknown[]) => void) | undefined;
    controlled = React.cloneElement(child, {
      value,
      onChange: (...args: unknown[]) => {
        const first = args[0];
        const next = first && typeof first === 'object' && 'target' in first
          ? (first as { target: { value?: unknown } }).target.value
          : first;
        ctx.setValue(name, next);
        onChange?.(...args);
      },
    } as Record<string, unknown>);
  }

  if (props.noStyle) return <>{controlled}</>;

  return (
    <div className={cx('form-item flex flex-col gap-1', props.className)} style={props.style}>
      {props.label ? <Label isInvalid={!!error}>{props.label}</Label> : null}
      {controlled}
      {error ? (
        <span className={hintTextClassName(true)}>{error}</span>
      ) : props.extra ? (
        <HintText>{props.extra}</HintText>
      ) : null}
    </div>
  );
}

function useWatchValue(
  name: string,
  form?: FormInstance & { __ctx?: FormContextValue; __subscribe?: (fn: () => void) => () => void },
) {
  const [value, setValue] = useState<unknown>(undefined);
  useEffect(() => {
    if (!form?.__ctx) return;
    setValue(form.__ctx.values[name]);
    return form.__subscribe?.(() => setValue(form.__ctx?.values[name]));
  }, [form, name]);
  return value;
}

export function useWatch(
  name: string,
  form?: FormInstance & { __ctx?: FormContextValue; __subscribe?: (fn: () => void) => () => void },
) {
  return useWatchValue(name, form);
}

export default Object.assign(Form, {
  Item: FormItem,
  useForm,
  useWatch: useWatchValue,
});
