export const MessageBubble = ({ message }) => (
  <div className={`p-4 rounded-2xl ${
    message.sender === 'user' ? 'bg-blue-600 text-white' : 'bg-white border'
  }`}>
    {message.text}
  </div>
);