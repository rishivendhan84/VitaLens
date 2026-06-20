import { useCallback, useRef, useState, type DragEvent, type ChangeEvent } from 'react';
import { motion } from 'framer-motion';

interface ImageUploaderProps {
  /** Called with the chosen image file once selected/dropped. */
  onSelect: (file: File) => void;
  /** Disable interaction (e.g. while a scan is uploading or quota is exhausted). */
  disabled?: boolean;
}

const ACCEPTED = 'image/*';

/**
 * Drag-and-drop / click-to-pick image uploader with an inline preview.
 * Purely presentational — the parent owns the upload mutation.
 */
export function ImageUploader({ onSelect, disabled = false }: ImageUploaderProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const handleFile = useCallback(
    (file: File | undefined) => {
      if (!file || !file.type.startsWith('image/')) {
        return;
      }
      setPreviewUrl((prev) => {
        if (prev) {
          URL.revokeObjectURL(prev);
        }
        return URL.createObjectURL(file);
      });
      onSelect(file);
    },
    [onSelect]
  );

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>): void => {
    handleFile(event.target.files?.[0]);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    setIsDragging(false);
    if (disabled) {
      return;
    }
    handleFile(event.dataTransfer.files?.[0]);
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    if (!disabled) {
      setIsDragging(true);
    }
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    setIsDragging(false);
  };

  const openPicker = (): void => {
    if (!disabled) {
      inputRef.current?.click();
    }
  };

  return (
    <motion.div
      whileHover={disabled ? undefined : { scale: 1.01 }}
      whileTap={disabled ? undefined : { scale: 0.99 }}
      onClick={openPicker}
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled}
      onKeyDown={(e) => {
        if (!disabled && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          openPicker();
        }
      }}
      className={[
        'flex min-h-[16rem] cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed p-8 text-center transition-colors',
        isDragging ? 'border-purple-500 bg-purple-50/60' : 'border-gray-300 bg-white/40',
        disabled ? 'cursor-not-allowed opacity-50' : 'hover:border-purple-400',
      ].join(' ')}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED}
        className="hidden"
        onChange={handleInputChange}
        disabled={disabled}
      />

      {previewUrl ? (
        <img
          src={previewUrl}
          alt="Selected meal preview"
          className="max-h-56 w-auto rounded-xl object-contain shadow-md"
        />
      ) : (
        <>
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-gradient-to-r from-purple-500 to-pink-500 text-2xl text-white">
            +
          </div>
          <p className="font-semibold text-gray-700">Drop a meal photo here</p>
          <p className="text-sm text-gray-500">or click to choose an image</p>
        </>
      )}
    </motion.div>
  );
}

export default ImageUploader;
