"""Todo 管理服务模块。
提供日程数据的查询功能，从 t_schedule 和 t_schedule_save 表中获取数据。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import json
from datetime import datetime, timedelta

from sqlalchemy import text

from core.config import app_logger
from core.db import db_obj
from core.db.db_mgr import db_mgr
from core.tools import serialize_data, serialize_object_list
from core.types.todo_data import ScheduleData, ScheduleSave

log = app_logger


class TodoMgr:
    """Todo 管理类，封装日程数据的操作"""

    @staticmethod
    def _save_row(todo_id: int, date: str) -> Optional[dict]:
        row = db_obj.session.execute(text("""
            SELECT * FROM t_schedule_save WHERE schedule_id = :id AND date = :date ORDER BY id LIMIT 1
        """), {'id': todo_id, 'date': date}).mappings().first()
        return dict(row) if row is not None else None

    @staticmethod
    def _content_at(todo_id: int, date: str) -> Optional[dict]:
        content = db_obj.session.execute(text("""
            SELECT content FROM t_schedule_content_version
            WHERE schedule_id = :id AND effective_date <= :date ORDER BY effective_date DESC LIMIT 1
        """), {'id': todo_id, 'date': date}).scalar()
        return json.loads(content) if content else None

    @staticmethod
    def _json_db_value(data: Any) -> Optional[str]:
        """写入 JSON 列：已是字符串则原样保留，避免双重编码。"""
        if data is None:
            return None
        if isinstance(data, str):
            return data
        return serialize_data(data)

    def _convert_schedules_to_list(self, schedules: List[dict]) -> List[dict]:
        """将数据库日程记录转换为 ScheduleData 列表"""
        return [ScheduleData.from_db_rows(schedule).to_dict() for schedule in schedules]

    def get_todo_list_by_time_range(self, start_time: str, end_time: str, user_id: int) -> Dict[str, Any]:
        """
        按时间范围获取日程列表

        Args:
            start_time: 开始时间（格式：YYYY-MM-DD）
            end_time: 结束时间（格式：YYYY-MM-DD）
            user_id: 用户ID

        Returns:
            日程列表数据
        """
        try:
            schedules_result = self._get_schedules_in_time_range(start_time, end_time, user_id)
            if schedules_result.get('code') != 0:
                return schedules_result

            schedule_list = [ScheduleData.from_db_rows(
                row, content_version=self._content_at(row['id'], max(start_time, row['start_ts'][:10]))
            ).to_dict() for row in schedules_result['data']]

            return {
                "code": 0,
                "msg": "ok",
                "data": {
                    "data": schedule_list,
                    "totalCount": len(schedule_list),
                    "pageNum": 1,
                    "pageSize": len(schedule_list),
                    "totalPage": 1
                }
            }
        except Exception as e:
            log.error(f"[TodoMgr] 按时间范围获取日程列表异常: {e}", exc_info=True)
            return {"code": -1, "msg": f'error: {str(e)}'}

    def get_todo_list(self, user_id: int, page_num: int = 1, page_size: int = 20) -> Dict[str, Any]:
        """
        获取日程列表（分页）

        Args:
            user_id: 用户ID
            page_num: 页码，默认1
            page_size: 每页数量，默认20

        Returns:
            日程列表数据，包含分页信息
        """
        try:
            result = db_mgr.get_list(table='t_schedule',
                                     page_num=page_num,
                                     page_size=page_size,
                                     conditions={'user_id': user_id})

            if result.get('code') != 0:
                return result

            schedules = result['data'].get('data', []) if result.get('data') else []
            schedule_list = self._convert_schedules_to_list(schedules)

            return {
                "code": 0,
                "msg": "ok",
                "data": {
                    "data": schedule_list,
                    "totalCount": result['data'].get('totalCount', 0),
                    "pageNum": page_num,
                    "pageSize": page_size,
                    "totalPage": result['data'].get('totalPage', 0)
                }
            }
        except Exception as e:
            log.error(f"[TodoMgr] 获取日程列表异常: {e}", exc_info=True)
            return {"code": -1, "msg": f'error: {str(e)}'}

    def _get_schedules_in_time_range(self, start_time: str, end_time: str, user_id: int) -> Dict[str, Any]:
        """
        获取用户在指定时间范围内的日程模板。

        Args:
            start_time: 开始时间（格式：YYYY-MM-DD）
            end_time: 结束时间（格式：YYYY-MM-DD）
            user_id: 用户ID

        Returns:
            包含日程列表的字典，格式为 {"code": 0, "msg": "ok", "data": [schedules]}
        """
        try:
            # 获取用户的可能在时间范围内显示的日程模板
            # start_ts/end_ts/repeat_end_ts 均为纯日期 YYYY-MM-DD，字符串比较即可
            end_ts_bound = end_time
            schedules_sql = f"""
                SELECT * FROM t_schedule 
                WHERE user_id = {user_id}
                  AND start_ts <= '{end_ts_bound}'
                  AND (
                    (repeat != 0 AND (repeat_end_ts IS NULL OR repeat_end_ts >= '{start_time}'))
                    OR (repeat = 0 AND (end_ts IS NULL OR end_ts >= '{start_time}'))
                  )
            """
            schedules_result = db_mgr.query(schedules_sql)

            if schedules_result.get('code') != 0:
                return schedules_result

            return {"code": 0, "msg": "ok", "data": schedules_result['data']}
        except Exception as e:
            log.error(f"[TodoMgr] 获取时间范围内日程异常: {e}", exc_info=True)
            return {"code": -1, "msg": f'error: {str(e)}'}

    def get_todo_calendar(self, start_time: str, end_time: str, user_id: int) -> Dict[str, Any]:
        """获取指定时间范围内的日历数据，返回每天的 ScheduleData 列表。"""
        try:
            # 1. 获取时间范围内的日程模板
            schedules_result = self._get_schedules_in_time_range(start_time, end_time, user_id)
            if schedules_result.get('code') != 0:
                return schedules_result

            schedules = schedules_result['data']

            # 2. 获取时间范围内的存档数据
            params = {'start': start_time, 'end': end_time, 'user_id': user_id}
            saves = {}
            for row in db_obj.session.execute(text("""
                SELECT s.* FROM t_schedule_save s JOIN t_schedule t ON t.id = s.schedule_id
                WHERE t.user_id = :user_id AND s.date BETWEEN :start AND :end ORDER BY s.id
            """), params).mappings():
                saves.setdefault((row['schedule_id'], row['date']), row)

            changes = {}
            for row in db_obj.session.execute(text("""
                SELECT v.* FROM t_schedule_content_version v JOIN t_schedule t ON t.id = v.schedule_id
                WHERE t.user_id = :user_id AND (
                    v.effective_date BETWEEN :start AND :end OR v.effective_date = (
                        SELECT MAX(effective_date) FROM t_schedule_content_version
                        WHERE schedule_id = v.schedule_id AND effective_date < :start
                    )
                ) ORDER BY v.effective_date
            """), params).mappings():
                changes.setdefault(max(row['effective_date'], start_time), {})[row['schedule_id']] = json.loads(row['content'])
            active_content = {}

            # 3. 按日期组织数据
            result = {}
            start_dt = datetime.strptime(start_time, '%Y-%m-%d')
            end_dt = datetime.strptime(end_time, '%Y-%m-%d')
            current_dt = start_dt

            while current_dt <= end_dt:
                date_str = current_dt.strftime('%Y-%m-%d')
                result[date_str] = []
                active_content.update(changes.get(date_str, {}))

                # 为每个日程模板判断是否在该日期显示
                for schedule in schedules:
                    if not self._should_show_on_date(schedule, current_dt):
                        continue

                    # 查找该日期的存档
                    save = saves.get((schedule['id'], date_str))

                    # 创建 ScheduleData（会自动应用覆盖数据）
                    schedule_data = ScheduleData.from_db_rows(schedule, save, active_content.get(schedule['id']))
                    result[date_str].append(schedule_data.to_dict())

                current_dt += timedelta(days=1)

            return {"code": 0, "msg": "ok", "data": result}
        except Exception as e:
            log.error(f"[TodoMgr] 获取日历数据异常: {e}", exc_info=True)
            return {"code": -1, "msg": f'error: {str(e)}'}

    def _should_show_on_date(self, schedule: dict, target_dt: datetime) -> bool:
        """判断日程是否在指定日期显示（按照前端逻辑）"""
        try:
            start_ts = schedule.get('start_ts')
            if not start_ts:
                return False

            start_dt = datetime.fromisoformat(start_ts.replace('Z', '+00:00'))
            start_day = start_dt.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)

            target_day = target_dt.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)

            if start_day > target_day:
                return False

            if start_day == target_day:
                return True

            repeat_end_ts = schedule.get('repeat_end_ts')
            if repeat_end_ts:
                repeat_end_dt = datetime.fromisoformat(repeat_end_ts.replace('Z', '+00:00'))
                if repeat_end_dt.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None) < target_day:
                    return False

            repeat = schedule.get('repeat', 0)

            if repeat == 1:  # daily
                return True
            elif repeat == 2:  # weekly
                return target_dt.isoweekday() % 7 == start_dt.isoweekday() % 7
            elif repeat == 3:  # monthly
                return target_dt.day == start_dt.day
            elif repeat == 4:  # annually
                return target_dt.day == start_dt.day and target_dt.month == start_dt.month
            elif repeat == 5:  # workday
                return target_dt.isoweekday() < 6
            elif repeat == 6:  # weekend
                return target_dt.isoweekday() >= 6
            elif repeat == 999:  # custom
                repeat_data = json.loads(schedule['repeat_data']) if schedule.get('repeat_data') else {}
                return (target_dt.isoweekday() % 7) in repeat_data.get('week', [])
            else:
                return False
        except Exception as e:
            log.error(f"[TodoMgr] 判断日程显示异常: {e}", exc_info=True)
            return False

    def _get_plan_name(self, user_id: int) -> str:
        """根据 user_id 查用户名，返回计划名称如'灿灿计划'"""
        try:
            r = db_mgr.query(f"SELECT name FROM t_user WHERE id = {user_id}")
            if r.get('code') == 0 and r.get('data'):
                user_name = r['data'][0].get('name', '')
                if user_name:
                    return f"{user_name}计划"
        except Exception:
            pass
        return ''

    def create_todo(self, schedule_data: ScheduleData) -> Dict[str, Any]:
        """
        创建日程。

        Args:
            schedule_data: 日程数据对象

        Returns:
            操作结果
        """
        try:
            # 将 ScheduleData 转换为数据库字段
            db_data = {
                'name': self._get_plan_name(schedule_data.userId),
                'title': schedule_data.title,
                'start_ts': schedule_data.startTs,
                'end_ts': schedule_data.endTs,
                'all_day': schedule_data.allDay,
                'reminder': schedule_data.reminder,
                'repeat': schedule_data.repeat,
                'repeat_data': serialize_data(schedule_data.repeatData),
                'repeat_end_ts': schedule_data.repeatEndTs,
                'color': schedule_data.color,
                'priority': schedule_data.priority,
                'group_id': schedule_data.groupId,
                'order_idx': schedule_data.order,
                'score': schedule_data.score,
                'subtasks': serialize_object_list(schedule_data.subtasks),
                'user_id': schedule_data.userId
            }

            result = db_mgr.set_data('t_schedule', db_data)
            if result.get('code') == 0:
                log.info(f"[TodoMgr] 创建日程成功: id={result.get('data')}")
            else:
                log.error(f"[TodoMgr] 创建日程失败: {result.get('msg')}")
            return result
        except Exception as e:
            log.error(f"[TodoMgr] 创建日程异常: {e}", exc_info=True)
            return {"code": -1, "msg": f'error: {str(e)}'}

    def get_todo(self, todo_id: int, date: str, user_id: int) -> Dict[str, Any]:
        """
        获取单个日程在指定日期的详情（含完成状态和覆盖数据）。

        Args:
            todo_id: 日程ID
            date: 日期（格式：YYYY-MM-DD）
            user_id: 用户ID

        Returns:
            日程详情数据
        """
        try:
            # 1. 从 t_schedule 表获取日程模板
            result = db_mgr.get_data('t_schedule', todo_id, '*')
            if result.get('code') != 0:
                return result

            row = result.get('data')
            if not row or row.get('user_id') != user_id:
                return {"code": -1, "msg": "日程不存在或无权限"}

            # 2. 从 t_schedule_save 表获取该日期的存档数据
            schedule = ScheduleData.from_db_rows(row, self._save_row(todo_id, date), self._content_at(todo_id, date))

            log.info(f"[TodoMgr] 获取日程详情成功: todo_id={todo_id}, date={date}, user_id={user_id}")
            return {"code": 0, "msg": "ok", "data": schedule.to_dict()}

        except Exception as e:
            log.error(f"[TodoMgr] 获取日程详情异常: {e}", exc_info=True)
            return {"code": -1, "msg": f'error: {str(e)}'}

    def update_todo(self, todo_id: int, schedule_data: ScheduleData) -> Dict[str, Any]:
        """
        更新日程模板，不处理存档。只更新传入的非空字段。
        """
        try:
            db_data: Dict[str, Any] = {'id': todo_id}

            def _set(key: str, value: Any, *, default=None) -> None:
                if value is not None and value != default:
                    db_data[key] = value

            _set('name', self._get_plan_name(schedule_data.userId) if schedule_data.userId else None)
            _set('title', schedule_data.title, default='')
            _set('start_ts', schedule_data.startTs, default='')
            _set('end_ts', schedule_data.endTs, default='')
            _set('all_day', schedule_data.allDay)
            _set('reminder', schedule_data.reminder, default=0)
            _set('repeat', schedule_data.repeat, default=0)
            if schedule_data.repeatData is not None:
                db_data['repeat_data'] = serialize_data(schedule_data.repeatData)
            _set('repeat_end_ts', schedule_data.repeatEndTs, default='')
            _set('color', schedule_data.color, default=0)
            _set('priority', schedule_data.priority, default=-1)
            _set('group_id', schedule_data.groupId, default=-1)
            _set('order_idx', schedule_data.order)
            _set('score', schedule_data.score)
            if schedule_data.subtasks is not None:
                db_data['subtasks'] = serialize_object_list(schedule_data.subtasks)
            _set('user_id', schedule_data.userId)

            result = db_mgr.set_data('t_schedule', db_data)
            if result.get('code') == 0:
                log.info(f"[TodoMgr] 更新日程成功: id={todo_id}")
            else:
                log.error(f"[TodoMgr] 更新日程失败: {result.get('msg')}")
            return result
        except Exception as e:
            log.error(f"[TodoMgr] 更新日程异常: {e}", exc_info=True)
            return {"code": -1, "msg": f'error: {str(e)}'}

    def edit_todo(self, todo_id: int, date: str, scope: Optional[str], content: Optional[dict],
                  timing: dict) -> Dict[str, Any]:
        """保存日期范围内的内容，并在同一事务内应用独立的模板排期修改。"""
        session = db_obj.session
        try:
            session.execute(text("BEGIN IMMEDIATE"))
            if session.execute(text("SELECT id FROM t_schedule WHERE id = :id"), {'id': todo_id}).scalar() is None:
                session.rollback()
                return {'code': -1, 'msg': '日程不存在'}

            params = {'id': todo_id, 'date': date, 'content': self._json_db_value(content)}
            if scope == 'future':
                session.execute(text("""
                    DELETE FROM t_schedule_content_version WHERE schedule_id = :id AND effective_date >= :date
                """), params)
                session.execute(text("""
                    INSERT INTO t_schedule_content_version (schedule_id, effective_date, content)
                    VALUES (:id, :date, :content)
                """), params)
                session.execute(text("""
                    UPDATE t_schedule_save SET schedule_override = NULL
                    WHERE schedule_id = :id AND date >= :date AND schedule_override IS NOT NULL
                """), params)
            elif scope == 'single':
                existing = self._save_row(todo_id, date)
                if existing:
                    session.execute(text("UPDATE t_schedule_save SET schedule_override = :content WHERE id = :save_id"),
                                    {**params, 'save_id': existing['id']})
                else:
                    session.execute(text("""
                        INSERT INTO t_schedule_save (schedule_id, date, state, subtasks, schedule_override)
                        VALUES (:id, :date, 0, '{}', :content)
                    """), params)

            timing_columns = {
                'startTs': 'start_ts',
                'endTs': 'end_ts',
                'allDay': 'all_day',
                'reminder': 'reminder',
                'repeat': 'repeat',
                'repeatData': 'repeat_data',
                'repeatEndTs': 'repeat_end_ts',
            }
            updates = {column: timing[key] for key, column in timing_columns.items() if key in timing}
            if 'repeat_data' in updates:
                updates['repeat_data'] = self._json_db_value(updates['repeat_data'])
            if updates:
                assignments = ', '.join(f'{column} = :{column}' for column in updates)
                session.execute(text(f"UPDATE t_schedule SET {assignments} WHERE id = :id"), {**updates, 'id': todo_id})

            session.commit()
            return {'code': 0, 'msg': 'ok'}
        except Exception as e:
            session.rollback()
            log.error(f"[TodoMgr] 保存日程内容失败: {e}", exc_info=True)
            return {'code': -1, 'msg': f'error: {e}'}

    def delete_todo(self, todo_id: int) -> Dict[str, Any]:
        """删除日程及其内容版本和每日存档。"""
        session = db_obj.session
        try:
            session.execute(text("BEGIN IMMEDIATE"))
            params = {'id': todo_id}
            session.execute(text("DELETE FROM t_schedule_content_version WHERE schedule_id = :id"), params)
            session.execute(text("DELETE FROM t_schedule_save WHERE schedule_id = :id"), params)
            result = session.execute(text("DELETE FROM t_schedule WHERE id = :id"), params)
            session.commit()
            return {'code': 0, 'msg': 'ok', 'data': result.rowcount}
        except Exception as e:
            session.rollback()
            log.error(f"[TodoMgr] 删除日程异常: {e}", exc_info=True)
            return {'code': -1, 'msg': f'error: {e}'}

    def save_todo(self, schedule_save: ScheduleSave) -> Dict[str, Any]:
        """只写请求中提供的存档字段，积分与完成状态在同一事务提交。"""
        session = db_obj.session
        try:
            session.execute(text("BEGIN IMMEDIATE"))
            schedule_row = session.execute(text("SELECT * FROM t_schedule WHERE id = :id"),
                                           {'id': schedule_save.scheduleId}).mappings().first()
            if schedule_row is None:
                session.rollback()
                return {'code': -1, 'msg': '日程不存在'}
            existing = self._save_row(schedule_save.scheduleId, schedule_save.date)
            old_state = (existing or {}).get('state') or 0
            values = {}
            if schedule_save.update_state:
                values['state'] = schedule_save.state
            if schedule_save.update_subtasks:
                values['subtasks'] = serialize_data(schedule_save.subtasks)
            if schedule_save.subtask_state_changes:
                saved_subtasks = json.loads(values.get('subtasks') or (existing or {}).get('subtasks') or '{}')
                if not isinstance(saved_subtasks, dict):
                    saved_subtasks = {}
                values['subtasks'] = serialize_data({**saved_subtasks, **schedule_save.subtask_state_changes})
            if schedule_save.update_schedule_override:
                override = schedule_save.scheduleOverride
                values['schedule_override'] = self._json_db_value(override.to_override_dict(
                    include_subtasks=override.override_subtasks_provided) if override else None)

            new_state = values.get('state', old_state)
            if new_state != old_state:
                if new_state == 1:
                    save_row = {**(existing or {}), **values}
                    content_version = self._content_at(schedule_save.scheduleId, schedule_save.date)
                    earned = ScheduleData.from_db_rows(schedule_row, save_row, content_version).score or 0
                    delta = max(0, earned)
                    values['score'] = delta
                else:
                    delta = -((existing or {}).get('score') or 0)
                    values['score'] = 0
                if delta:
                    session.execute(text("UPDATE t_user SET score = MAX(0, COALESCE(score, 0) + :delta) WHERE id = :id"),
                                    {'delta': delta, 'id': schedule_row['user_id']})

            if existing:
                save_id = existing['id']
                if values:
                    assignments = ', '.join(f'{column} = :{column}' for column in values)
                    session.execute(text(f"UPDATE t_schedule_save SET {assignments} WHERE id = :id"),
                                    {**values, 'id': save_id})
            else:
                values = {'schedule_id': schedule_save.scheduleId, 'date': schedule_save.date,
                          'state': 0, 'subtasks': '{}', **values}
                columns = ', '.join(values)
                placeholders = ', '.join(f':{column}' for column in values)
                result = session.execute(text(f"INSERT INTO t_schedule_save ({columns}) VALUES ({placeholders})"), values)
                save_id = result.lastrowid
            session.commit()
            return {'code': 0, 'msg': 'ok', 'data': save_id}
        except Exception as e:
            session.rollback()
            log.error(f"[TodoMgr] 保存日程状态异常: {e}", exc_info=True)
            return {'code': -1, 'msg': f'error: {e}'}


todo_mgr = TodoMgr()
