import { useEffect, useRef, useState } from 'react'
import { reportFileType } from '../reportFiles'

function ImagePreview({ item, onRemove, disabled }) {
  const type = reportFileType(item.file.name)
  const imageRef = useRef(null)
  const [failedPreview, setFailedPreview] = useState(false)
  const showImage = type !== 'PDF' && !failedPreview && typeof URL.createObjectURL === 'function'

  useEffect(() => {
    const image = imageRef.current
    if (!showImage || !image) return
    const url = URL.createObjectURL(item.file)
    image.src = url
    return () => {
      image.removeAttribute('src')
      URL.revokeObjectURL(url)
    }
  }, [item.file, showImage])

  return (
    <li className="scanora-file-row">
      <div className="scanora-file-preview" aria-hidden="true">
        {showImage ? (
          <img
            ref={imageRef}
            alt=""
            width="40"
            height="48"
            loading="lazy"
            decoding="async"
            onError={() => setFailedPreview(true)}
          />
        ) : type === 'PDF' ? 'PDF' : 'IMG'}
      </div>
      <div className="scanora-file-details">
        <bdi className="scanora-file-name">{item.file.name}</bdi>
        <span className="scanora-file-meta">
          {type} · {item.sizeLabel}{failedPreview && ' · Preview unavailable'}
        </span>
      </div>
      <button
        type="button"
        onClick={(event) => onRemove(item.id, event)}
        disabled={disabled}
        aria-label={`Remove ${item.file.name}`}
        className="scanora-icon-control scanora-focus-ring"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true">
          <path strokeLinecap="round" d="M7 7l10 10M17 7 7 17" />
        </svg>
      </button>
    </li>
  )
}

export default ImagePreview
