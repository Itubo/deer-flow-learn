// 这个文件负责保存 chatbox 相关的轻量类型定义。
// 它只放跨组件、跨工具函数都会复用的基础类型，避免这些类型散落在多个文件里。
// 当页面、组件或 helper 只需要共享“数据长什么样”时，优先从这里取类型。

// 使用场景：侧边栏、移动端会话列表，以及页面标题推导都需要会话摘要时使用。
// 实现效果：用一个统一结构描述“列表里的一条会话”，把完整消息数组和摘要信息区分开。
export type Conversation = {
  id: string;
  title: string;
  preview: string;
  time: string;
};

// 使用场景：欢迎区输入框和聊天页脚输入框共用同一个组件时使用。
// 实现效果：通过两个明确的字面量类型，区分“居中布局”和“页脚布局”两种输入框形态。
export type ComposerVariant = "centered" | "footer";
