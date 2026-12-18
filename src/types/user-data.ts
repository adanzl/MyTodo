/**
 * 用户数据、日程计划、日程存档及日历数据生成。
 * 日程存档/覆盖规则及与后端约定见：docs/业务说明.md § 日程规则
 */
import avatar from "@/assets/images/avatar.svg";
import { CUSTOM_REPEAT_ID, RepeatData } from "@/types/schedule-type";
import { addScore, getUserInfo } from "@/api/api-user";
import dayjs from "dayjs";
import _ from "lodash";
import EventBus, { C_EVENT } from "@/types/event-bus";

export class User {
  id = -1;
  name = "";
  pwd = "";
  icon = `${avatar}`;
  admin = 0;
  score = 0;
  coin = 0;
  dScore = 0;
  dCoin = 0;
  /** 本次弹窗内金币变更备注（写入 addCoin msg） */
  coinMsg = "";
}

export class LotteryData {
  id: number = -1;
  name: string = "";
  imgId?: number;
  img?: string;
  weight: number = 1;
  highlight: boolean = false;
}

export class Subtask {
  id: number = -1;
  name?: string = "";
  order?: number = 0;
  score?: number = 0;
  imgIds: number[] = []; // 图片id列表
  state?: number = 0; // 完成状态：0-未完成，1-已完成
  static Copy(o: Subtask): Subtask {
    return {
      id: o.id,
      name: o.name,
      order: o.order,
      score: o.score,
      imgIds: o.imgIds?.concat(),
      state: o.state,
    };
  }
}

// 日程计划数据
export class ScheduleData {
  // ===== 日程数据 =====
  id: number = -1; // 任务id
  startTs?: dayjs.Dayjs; // 开始时间
  endTs?: dayjs.Dayjs; // 结束时间
  allDay?: boolean = true; // 是否全天
  reminder?: number = 0; // 提醒类型
  repeat?: number = 0; // 重复类型
  repeatData?: RepeatData = new RepeatData(); // 重复数据
  repeatEndTs?: dayjs.Dayjs; // 重复结束类型
  // 以下字段为覆盖字段，用于覆盖默认值
  title?: string; // 任务标题
  color? = 0; // 颜色id
  priority? = -1; // 优先级
  groupId? = -1; // 分组id
  order? = 0; // 排序 数字越大越靠后
  score?: number; // 积分
  coin?: number = 0; // 金币奖励
  subtasks: Subtask[] = []; // 子任务列表
  state?: number = 0; // 完成状态：0-未完成，1-已完成
  saveScore?: number; // 通过这个任务获得的积分
  saveCoin?: number; // 当天实际获得的金币
  userId: number = -1; // 所属用户id
  static Copy(o: ScheduleData): ScheduleData {
    const ret = JSON.parse(JSON.stringify(o));
    ret.startTs = ret.startTs && dayjs(ret.startTs);
    ret.endTs = ret.endTs && dayjs(ret.endTs);
    ret.repeatEndTs = ret.repeatEndTs && dayjs(ret.repeatEndTs);
    ret.subtasks = [];
    if (o.subtasks) {
      for (const subtask of o.subtasks) {
        ret.subtasks.push(Subtask.Copy(subtask));
      }
    }
    return ret;
  }
  constructor() {
    this.startTs = dayjs().startOf("day");
    this.endTs = dayjs().startOf("day");
  }
}

/** 当天存档覆盖字段（/todo/save 的 schedule_override，非完整 ScheduleData） */
export type ScheduleOverridePayload = {
  title?: string;
  color?: number;
  priority?: number;
  groupId?: number;
  order?: number;
  score?: number;
  coin?: number;
  subtasks?: Array<Omit<Subtask, "state" | "score"> & { score?: number | null }>;
};

// 日程存档【每天】
export class ScheduleSave {
  date?: string; // 日期 YYYY-MM-DD
  scheduleId?: number; // 日程ID
  state: 0 | 1 = 0;
  subtasks: Record<number, number> = {}; // <number, number>;
  // 覆盖字段（本地存档可仍为完整 ScheduleData，接口层用 ScheduleOverridePayload）
  scheduleOverride?: ScheduleOverridePayload | ScheduleData;
  score?: number; // 通过这个任务获得的积分
  static Copy(o: ScheduleSave): ScheduleSave {
    const ret = new ScheduleSave();
    ret.state = o.state;
    ret.score = o.score;
    if (o.scheduleOverride) {
      ret.scheduleOverride =
        o.scheduleOverride instanceof ScheduleData
          ? ScheduleData.Copy(o.scheduleOverride)
          : JSON.parse(JSON.stringify(o.scheduleOverride));
    }
    if (o.subtasks) ret.subtasks = JSON.parse(JSON.stringify(o.subtasks));
    return ret;
  }
}

// 用户数据
export class UserData {
  id: number = -1; // 存档id
  name: string = ""; // 存档名称
  userId: number = -1; // 用户id
  schedules: ScheduleData[] = []; // 日程计划列表
  // 计划完成情况  日期->对应日期完成情况(任务id->完成情况)
  save: Record<string, Record<number, ScheduleSave>> = {};
  static Copy(o: UserData): UserData {
    const ret = new UserData();
    ret.id = o.id;
    ret.name = o.name;
    ret.schedules = [];
    for (const schedule of o.schedules) {
      ret.schedules.push(ScheduleData.Copy(schedule));
    }
    ret.save = JSON.parse(JSON.stringify(o.save));
    return ret;
  }
}

// 一天的数据
export class DayData {
  dt: dayjs.Dayjs = dayjs().startOf("day");
  events: ScheduleData[] = []; // 当天可见日程
  save?: Record<number, ScheduleSave> = {}; // 日程id->日程保存情况
  constructor(_dt?: dayjs.Dayjs) {
    if (_dt) this.dt = _dt;
  }
}

// 一个月的数据
export class MonthData {
  vid: number = 0;
  month: number = 0;
  year: number = 0;
  firstDayOfMonth: dayjs.Dayjs = dayjs().startOf("day");
  weekArr: DayData[][] = [];
}

export class UData {
  /**
   * 创建一个月的日历数据
   * @param datetime 当前月份的某一天
   * @param userData 用户数据
   * @param selectedDate 选中的日期
   * @returns 月份数据
   */
  public static createMonthData(
    datetime: dayjs.Dayjs,
    userData: UserData,
    selectedDate?: any
  ): MonthData {
    const firstDayOfMonth = datetime.startOf("month");
    let _dt = firstDayOfMonth.startOf("week");
    // console.log("firstDayOfWeek", _dt);
    const wArr: DayData[][] = [];
    do {
      const week: DayData[] = [];
      for (let i = 0; i < 7; i++) {
        const dayData = UData.createDayData(_dt, userData);
        if (selectedDate && selectedDate.value?.dt.unix() == _dt.unix()) {
          selectedDate.value = dayData;
        }
        week.push(dayData);
        _dt = _dt.add(1, "days");
      }
      wArr.push(week);
    } while (_dt.month() == datetime.month());
    // console.log("wArr", wArr);
    return {
      vid: datetime.year(),
      month: datetime.month(),
      year: datetime.year(),
      firstDayOfMonth: firstDayOfMonth,
      weekArr: wArr,
    } as MonthData;
  }
  /**
   * 创建一星期的日历数据
   * @param datetime 当前周的某一天
   * @param userData 用户数据
   * @param selectedDate 选中的日期
   * @returns 月份数据
   */
  public static createWeekData(
    datetime: dayjs.Dayjs,
    userData: UserData,
    selectedDate?: any
  ): MonthData {
    const firstDayOfMonth = datetime.startOf("month");
    let _dt = datetime.startOf("week");
    // console.log("firstDayOfWeek", _dt);
    const wArr: DayData[][] = [];
    const week: DayData[] = [];
    for (let i = 0; i < 7; i++) {
      const dayData = UData.createDayData(_dt, userData);
      if (selectedDate && selectedDate.value?.dt.unix() == _dt.unix()) {
        selectedDate.value = dayData;
      }
      week.push(dayData);
      _dt = _dt.add(1, "days");
    }
    wArr.push(week);
    return {
      vid: datetime.year(),
      month: datetime.month(),
      year: datetime.year(),
      firstDayOfMonth: firstDayOfMonth,
      weekArr: wArr,
    } as MonthData;
  }

  /**
   * 创建一天的数据
   * @param _dt 当前日期
   * @param userData 用户数据
   * @returns 当前日期的数据
   */
  public static createDayData(_dt: dayjs.Dayjs, userData: UserData): DayData {
    const dayData = new DayData(_dt);
    const ts = _dt.unix();
    const dKey = S_TS(_dt);
    let save: Record<number, ScheduleSave> | undefined = userData.save && userData.save[dKey];
    if (save && Object.keys(save).length === 0) {
      console.log("delete", dKey);
      delete userData.save[dKey];
      save = undefined;
    }
    for (const s of userData.schedules) {
      const schedule = ScheduleData.Copy(s);
      // schedule;
      const scheduleSave = save?.[schedule.id];
      if (scheduleSave && scheduleSave.scheduleOverride) {
        const os = scheduleSave.scheduleOverride;
        // 处理覆盖问题 - 使用 !== undefined 判断，支持默认值为 0 或 -1 的字段
        // 任务标题
        os.title !== undefined && (schedule.title = os.title);
        // 颜色 id
        os.color !== undefined && (schedule.color = os.color);
        // 优先级
        os.priority !== undefined && (schedule.priority = os.priority);
        // 分组 id
        os.groupId !== undefined && (schedule.groupId = os.groupId);
        // 排序
        os.order !== undefined && (schedule.order = os.order);
        // 积分
        os.score !== undefined && (schedule.score = os.score);
        os.coin !== undefined && (schedule.coin = os.coin);
        // 子任务列表
        os.subtasks !== undefined && (schedule.subtasks = os.subtasks);
      }
      if (schedule.startTs && schedule.startTs.startOf("day").unix() <= ts) {
        if (schedule.startTs.startOf("day").unix() === ts) {
          dayData.events.push(schedule);
          continue;
        }
        // 处理repeat
        if (schedule.repeatEndTs && schedule.repeatEndTs.unix() < ts) {
          continue;
        }
        if (schedule.repeat == 1) {
          // daily
          dayData.events.push(schedule);
        } else if (schedule.repeat == 2) {
          // weekly
          if (_dt.day() == schedule.startTs.day()) {
            dayData.events.push(schedule);
          }
        } else if (schedule.repeat == 3) {
          // monthly
          if (_dt.date() == schedule.startTs.date()) {
            dayData.events.push(schedule);
          }
        } else if (schedule.repeat == 4) {
          // yearly
          if (_dt.date() == schedule.startTs.date() && _dt.month() == schedule.startTs.month()) {
            dayData.events.push(schedule);
          }
        } else if (schedule.repeat == 5) {
          // workday
          if (_dt.day() !== 0 && _dt.day() !== 6) {
            dayData.events.push(schedule);
          }
        } else if (schedule.repeat == 6) {
          // weekend
          if (_dt.day() === 0 || _dt.day() === 6) {
            dayData.events.push(schedule);
          }
        } else if (schedule.repeat === CUSTOM_REPEAT_ID) {
          // 自定义repeat
          const day = dayData.dt.day();
          if (_.includes(schedule.repeatData?.week, day)) {
            dayData.events.push(schedule);
          }
        }
      }
    }
    // 排序日程
    dayData.save = save;
    dayData.events.sort((a: ScheduleData, b: ScheduleData) => {
      return UData.CmpScheduleData(a, b, save);
    });
    return dayData;
  }

  public static CmpScheduleData(
    a: ScheduleData,
    b: ScheduleData,
    save: Record<number, ScheduleSave> | undefined
  ): number {
    // 状态
    const sa: number = (save && save[a.id]?.state) ?? 0;
    const sb: number = (save && save[b.id]?.state) ?? 0;
    if (sa !== sb) {
      return sa - sb;
    }
    // order
    const oa: number = a.order ?? 99999;
    const ob: number = b.order ?? 99999;
    if (oa !== ob) {
      return oa - ob;
    }
    return (a.id ?? 0) - (b.id ?? 0);
  }

  public static CmpScheduleSubtasks(a: Subtask, b: Subtask) {
    // 新数据结构中，直接从 subtask.state 获取状态
    const sa: number = a.state ?? 0;
    const sb: number = b.state ?? 0;
    if (sa !== sb) {
      return sa - sb;
    }
    // order
    const oa: number = a.order ?? 99999;
    const ob: number = b.order ?? 99999;
    if (oa !== ob) {
      return oa - ob;
    }
    return (a.id ?? 0) - (b.id ?? 0);
  }
  /**
   * 设置日程存档，要同步奖励积分
   */
  public static setScheduleSave(
    dKey: string,
    userData: UserData,
    _scheduleData: ScheduleData,
    _scheduleSave: ScheduleSave
  ) {
    if (!(dKey in userData.save)) {
      userData.save[dKey] = {};
    }
    const map = userData.save[dKey];
    map![_scheduleData.id!] = _scheduleSave;
    const oriScore = _scheduleSave.score ?? 0; // 表示已经给的积分
    let desc = "";
    let dScore = 0; // 要变更的积分
    if (_scheduleSave.state === 1) {
      let newScore = _scheduleData.score ?? 0;
      // 处理子任务
      _.forEach(_scheduleData.subtasks, (v) => {
        newScore += v.score ?? 0;
        _scheduleSave.subtasks[v.id] = 1;
      });
      // +积分
      if (newScore > oriScore) {
        dScore += newScore - oriScore;
        _scheduleSave.score = newScore;
        desc += _scheduleData.title + " ";
        EventBus.$emit(C_EVENT.REWARD, {
          rewardType: "points",
          value: newScore - oriScore,
        });
      }
    } else {
      // -积分 减积分的地方 只核减任务的主积分
      if (_scheduleSave.score) {
        dScore -= _scheduleData.score ?? 0;
        _scheduleSave.score -= _scheduleData.score ?? 0;
        desc += _scheduleData.title + " ";
      }
    }
    // 变更积分 只能给日程的所有者加积分
    if (dScore !== 0) {
      // GlobalVar.user.score += dScore;
      desc = "[" + dKey + "]" + desc;
      getUserInfo(userData.userId).then((userInfo: any) => {
        userInfo.score += dScore;
        addScore(userData.userId, "schedule", dScore, "任务:" + desc).then(() => {
          EventBus.$emit(C_EVENT.UPDATE_USER_INFO);
        });
      });
    }
  }
  /**
   * 更新日程数据
   * @param userData 用户数据
   * @param _scheduleData 新的日程数据
   * @param _scheduleSave 新的日程存档数据
   * @param dt 当前日期
   * @param type 更新类型 all:更新日程和存档 cur:更新存档
   * @returns 是否更新成功
   */
  public static updateSchedularData(
    userData: UserData,
    _scheduleData: ScheduleData,
    _scheduleSave: ScheduleSave,
    dt: dayjs.Dayjs,
    type: string
  ): boolean {
    const dKey = S_TS(dt);
    if (type === "all") {
      // console.log("updateSchedularData", _scheduleData, _scheduleSave);
      // 日程变化
      if (_scheduleData.id === -1) {
        // add id userData.value.schedules id的最大值=1
        const id = userData.schedules.reduce((max, s) => (s.id! > max ? s.id! : max), 0) + 1;
        _scheduleData.id = id;
        userData.schedules.push(_scheduleData);
      } else {
        const idx = userData.schedules.findIndex((s) => s.id === _scheduleData.id);
        if (idx !== -1) {
          userData.schedules[idx] = _scheduleData;
        }
      }
      // 存档变化
      UData.setScheduleSave(dKey, userData, _scheduleData, _scheduleSave);
    } else if (type === "cur") {
      // 只管当天日程
      // 存档变化
      UData.setScheduleSave(dKey, userData, _scheduleData, _scheduleSave);
      _scheduleSave.scheduleOverride = _scheduleData;
    } else {
      return false;
    }
    return true;
  }

  static parseScheduleData(jsonStr: string): ScheduleData {
    const ret = JSON.parse(jsonStr) as ScheduleData;
    ret.startTs = dayjs(ret.startTs);
    ret.endTs = dayjs(ret.endTs);
    ret.repeatEndTs = ret.repeatEndTs && dayjs(ret.repeatEndTs);
    return ret;
  }

  static parseUserData(userDataStr: string): UserData {
    const ret = JSON.parse(userDataStr);
    if (ret.schedules === undefined) {
      ret.schedules = [];
    }
    if (ret.save === undefined) {
      ret.save = {};
    }
    for (let i = 0; i < ret.schedules.length; i++) {
      const schedule = ret.schedules[i];
      schedule.startTs = dayjs(schedule.startTs);
      schedule.endTs = dayjs(schedule.endTs);
      schedule.repeatEndTs = schedule.repeatEndTs && dayjs(schedule.repeatEndTs);
      if (schedule.subtasks === undefined) {
        schedule.subtasks = [];
      }
    }
    if (ret.wishList === undefined) {
      ret.wishList = [];
    }
    if (ret.wishProcess === undefined) {
      ret.wishProcess = 0;
    }
    return ret;
  }

  static CountScheduleReward(schedule: ScheduleData) {
    return (
      schedule.subtasks?.reduce((sum: number, t: any) => {
        return sum + (t.score ?? 0);
      }, 0) + (schedule.score ?? 0)
    );
  }
}
export const S_TS = (dt?: dayjs.Dayjs): string => {
  if (dt === undefined) return "";
  return dt.format("YYYY-MM-DD");
};

export default {};
