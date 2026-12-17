export const projects = [
  {
    id: "ve-bo",
    name: "VE-BO",
    title: "VE-BO 方案设计经验萃取",
    topic: "需求转化、方案取舍、设计原则",
    done: false,
    duration: 1938,
    items: [
      [
        "以真实业务问题作为方案设计起点",
        "当业务方已经提供明确的典型场景时，优先围绕案例解决问题，而不是追求能力模型的全面覆盖。",
        146,
        178,
        "他们希望我们解决手里的几个实际问题，所以我先看典型场景，再定方案边界。",
        ["业务问题", "典型场景", "方案边界"],
      ],
      [
        "按照底层问题而非表层场景进行案例归并",
        "识别不同案例中共通的挑战，将相似问题进行收敛。",
        277,
        435,
        "我把故事二和故事四合在一起，因为这两个故事面对的挑战是一样的。",
        ["案例差异", "共通挑战", "归并依据"],
      ],
      [
        "先设计内容，再设计项目呈现形式",
        "在阅读案例的同时完成问题分析与内容构思，随后考虑项目形式及文档表达。",
        1200,
        1290,
        "看案例时我就开始想要讲什么，等内容确定了再想用什么形式呈现。",
        ["内容构思", "呈现形式"],
      ],
    ],
    tasks: [
      ["典型业务案例原稿", "核对需求背景"],
      ["方案迭代对照稿", "核对取舍依据"],
    ],
    tags: ["需求到方案转化", "案例归并", "方案取舍", "能力匹配"],
  },
  {
    id: "ad",
    name: "AD 领导力",
    title: "AD 领导力项目经验萃取",
    topic: "需求诊断、项目设计",
    done: true,
    duration: 1575,
    items: [
      [
        "从团队反馈中定位管理难点",
        "结合直属下属的描述，识别授权过程中反复出现的问题。",
        190,
        218,
        "我先问团队，最近哪件事反复等领导拍板。",
        ["团队反馈", "授权"],
      ],
      [
        "用真实任务检验授权效果",
        "在项目中设置观察节点，回看决策权是否转移。",
        735,
        780,
        "第二周我们复盘了谁在做决定。",
        ["任务复盘"],
      ],
    ],
    tasks: [["管理者反馈表", "核对授权变化"]],
    tags: ["需求诊断", "授权实践"],
  },
  {
    id: "training",
    name: "培训项目设计",
    title: "培训项目设计方法萃取",
    topic: "专家通用设计经验",
    done: true,
    duration: 1100,
    items: [
      [
        "从结课作品倒推练习顺序",
        "先列出作品评价标准，再拆解每轮练习。",
        85,
        120,
        "我会先做一份合格的结课作品，再把难点拆开练。",
        ["学习目标", "练习设计"],
      ],
    ],
    tasks: [],
    tags: ["练习设计", "学习目标"],
  },
] satisfies Project[];
export type Project = {
  id: string;
  name: string;
  title: string;
  topic: string;
  done: boolean;
  duration: number | null;
  items: [string, string, number, number, string, string[]][];
  tasks: string[][];
  tags: string[];
};
export const pad = (n: number) => String(n).padStart(2, "0");
export const time = (n: number | null) =>
  n === null ? "—" : pad(Math.floor(n / 60)) + ":" + pad(n % 60);

export const result = (p: Project) => `/projects/${p.id}/results/${p.id}-01`;
