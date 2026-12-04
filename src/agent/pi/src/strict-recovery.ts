export function hasStoredToolResult(messages: {role:string;toolCallId?:string}[], callId:string) {
  return messages.some(message=>message.role === "toolResult" && message.toolCallId === callId);
}

export function interruptedStrictRelease(toolName:string, argumentsValue: unknown) {
  if (toolName !== "strict_output" || !argumentsValue || typeof argumentsValue !== "object"
      || !("action" in argumentsValue) || argumentsValue.action !== "files") return null;
  return {
    error_code:"strict_release_unconfirmed",
    message:"A file release was interrupted before its result was recorded. Inspect existing files without changing them. Ask the user to confirm before submitting any replacement for those paths.",
  };
}
