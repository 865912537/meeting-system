import axios, {
  type AxiosError, type AxiosRequestConfig, type InternalAxiosRequestConfig,
} from 'axios';
import { message } from '@/ui';

const instance = axios.create({
  baseURL: '/api/v1',
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
});

function handleUnauthorized() {
  sessionStorage.removeItem('meeting_token');
  sessionStorage.removeItem('meeting_user');
  if (window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

instance.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = sessionStorage.getItem('meeting_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

instance.interceptors.response.use(
  (response) => {
    const payload = response.data;
    if (payload && typeof payload === 'object' && 'code' in payload) {
      if (payload.code === 200 || payload.code === 201) return payload.data;
      if (payload.code === 401) handleUnauthorized();
      message.error(payload.message || '请求失败');
      return Promise.reject(new Error(payload.message || '请求失败'));
    }
    return payload;
  },
  (error: AxiosError<{ message?: string; code?: number }>) => {
    if (error.response?.status === 401) {
      handleUnauthorized();
      message.error('登录已过期，请重新登录');
    } else if (!error.response) {
      message.error('网络连接失败，请检查网络后重试');
    } else {
      message.error(error.response.data?.message || `服务器错误（${error.response.status}）`);
    }
    return Promise.reject(error);
  },
);

/** 类型化请求封装：拦截器已解包 {code,message,data}，这里将返回类型收敛为 data 本身。 */
const request = {
  get: <T = any>(url: string, config?: AxiosRequestConfig): Promise<T> =>
    instance.get(url, config) as unknown as Promise<T>,
  post: <T = any>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    instance.post(url, data, config) as unknown as Promise<T>,
  put: <T = any>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    instance.put(url, data, config) as unknown as Promise<T>,
  delete: <T = any>(url: string, config?: AxiosRequestConfig): Promise<T> =>
    instance.delete(url, config) as unknown as Promise<T>,
  /** 带认证的下载：axios 请求拦截器自动附加 Token，避免 <a href> 直链被 401 拒绝。 */
  download: async (url: string, fileName: string) => {
    // 响应拦截器已解包为 response.data，这里按实际运行时结构修正类型
    const blob = await instance.get<Blob>(url, { responseType: 'blob' }) as unknown as Blob;
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  },
};

export default request;
