import Markdown from 'react-markdown'

const allowedElements = [
  'p', 'strong', 'em', 'ul', 'ol', 'li', 'blockquote', 'code', 'pre',
  'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'a',
]
const heading = ({ children }) => <h4>{children}</h4>
const markdownComponents = {
  a: ({ children }) => <span>{children}</span>,
  h1: heading, h2: heading, h3: heading, h4: heading, h5: heading, h6: heading,
}

export default function ChatMarkdown({ children }) {
  return (
    <Markdown skipHtml allowedElements={allowedElements} unwrapDisallowed
      urlTransform={() => ''} components={markdownComponents}>{children}</Markdown>
  )
}
