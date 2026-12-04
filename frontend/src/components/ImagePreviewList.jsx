import { formatFileSize } from '../reportFiles'
import ImagePreview from './ImagePreview'

function ImagePreviewList({ items, onRemove, onClearAll, disabled }) {
  if (!items.length) return null
  const totalBytes = items.reduce((sum, item) => sum + item.file.size, 0)

  return (
    <div className="scanora-file-list">
      <div className="scanora-file-list-header">
        <p className="scanora-file-list-label">
          Selected files ({items.length}) <span>· {formatFileSize(totalBytes)} total</span>
        </p>
        <button
          type="button"
          onClick={onClearAll}
          disabled={disabled}
          className="scanora-text-control scanora-focus-ring"
        >
          Clear files
        </button>
      </div>
      <ul className="scanora-file-rows" aria-label="Selected report files">
        {items.map((item) => <ImagePreview key={item.id} item={item} onRemove={onRemove} disabled={disabled} />)}
      </ul>
    </div>
  )
}

export default ImagePreviewList
