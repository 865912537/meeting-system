import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { toast } from '@/components/base/toast/toast';
import { UploadOutlined, DeleteOutlined, PaperClipOutlined } from '@ant-design/icons';
import { attachmentApi, type Attachment } from '@/api/opinions';
import { formatFileSize } from '@/utils/format';

interface Props {
  relatedType: 'meeting' | 'leader_opinion' | 'member_opinion' | 'project_info';
  relatedId: number | null;
  fieldKey?: string;
  disabled?: boolean;
  initialFiles?: Attachment[];
  onChange?: () => void;
  /** 未保存记录时，选择的文件暂存于此（受控），保存成功后由父组件统一上传 */
  pendingFiles?: File[];
  onPendingFilesChange?: (files: File[]) => void;
}

const ALLOWED = ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.zip', '.rar', '.jpg', '.jpeg', '.png'];

/** 校验文件格式与大小，返回是否合法。 */
function validateFile(file: File): boolean {
  if (!ALLOWED.some((ext) => file.name.toLowerCase().endsWith(ext))) {
    toast.error('仅支持 PDF/Word/Excel/PPT/压缩包/图片格式');
    return false;
  }
  if (file.size > 10 * 1024 * 1024) { toast.error('单个文件不能超过 10MB'); return false; }
  return true;
}

export default function FileUpload({
  relatedType, relatedId, fieldKey, disabled, initialFiles = [], onChange, pendingFiles = [], onPendingFilesChange,
}: Props) {
  const [files, setFiles] = useState<Attachment[]>([]);
  const [uploading, setUploading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setFiles(relatedId ? initialFiles : []);
  }, [relatedId, JSON.stringify(initialFiles)]);

  const handleFiles = async (picked: FileList | null) => {
    if (!picked?.length) return;
    const valid = Array.from(picked).filter(validateFile);
    // 记录尚未保存：暂存到父组件 state，等保存成功后统一上传
    if (!relatedId) {
      if (onPendingFilesChange) onPendingFilesChange([...pendingFiles, ...valid]);
      toast.success(`已暂存 ${valid.length} 个文件，保存后随记录一并上传`);
      if (inputRef.current) inputRef.current.value = '';
      return;
    }
    setUploading(true);
    try {
      for (const file of valid) {
        try {
          const result: any = await attachmentApi.upload(file, relatedType, relatedId, fieldKey);
          setFiles((prev) => [...prev, {
            id: result.id, file_name: result.file_name, file_size: result.file_size,
            file_type: result.file_type, created_at: result.created_at,
          }]);
          toast.success('上传成功');
        } catch { /* 拦截器已提示 */ }
      }
      onChange?.();
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = '';
    }
  };

  const removePending = (index: number) => {
    onPendingFilesChange?.(pendingFiles.filter((_, i) => i !== index));
  };

  const remove = async (file: Attachment) => {
    try {
      await attachmentApi.remove(file.id);
      setFiles((prev) => prev.filter((f) => f.id !== file.id));
      toast.success('附件已删除');
      onChange?.();
    } catch { /* 拦截器已提示 */ }
  };

  const showPending = !relatedId && pendingFiles.length > 0;
  return (
    <div>
      <input
        ref={inputRef}
        type="file"
        multiple
        style={{ display: 'none' }}
        onChange={(e) => void handleFiles(e.target.files)}
      />
      <Button
        variant="secondary"
        leadingIcon={UploadOutlined as any}
        disabled={disabled || uploading}
        onClick={() => inputRef.current?.click()}
      >
        {uploading ? '上传中…' : '上传附件'}
      </Button>
      <div style={{ marginTop: 6 }}>
        {files.map((f) => (
          <div className="file-list-item" key={f.id}>
            <span>
              <PaperClipOutlined />{' '}
              <a href="#" onClick={(e) => { e.preventDefault(); attachmentApi.download(f.id, f.file_name); }}>{f.file_name}</a>{' '}
              <span className="text-secondary">({formatFileSize(f.file_size)})</span>
            </span>
            {!disabled && (
              <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} aria-label="删除附件" onClick={() => void remove(f)} />
            )}
          </div>
        ))}
        {showPending && pendingFiles.map((f, i) => (
          <div className="file-list-item" key={`pending-${i}`}>
            <span>
              <PaperClipOutlined /> {f.name}{' '}
              <span className="text-secondary">({formatFileSize(f.size)})</span>{' '}
              <span className="native-pending-tag">待上传</span>
            </span>
            {!disabled && (
              <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} aria-label="移除暂存附件" onClick={() => removePending(i)} />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}