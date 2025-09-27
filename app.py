#!/usr/bin/env python
# 导出MongoDB和influxdb数据到指定文件，只需要指定reportTask表id即可，通过该记录查询MongoDB和influxdb数据存储

import datetime
import json
import os
import time
from configparser import ConfigParser

import pymongo
import pytz
from influxdb import InfluxDBClient

from pylib.core import utils
from pylib.logger import get_logger

log = get_logger()

#  实例化configParser对象
cfg = ConfigParser()
cfg.read(f'{os.getcwd()}/conf.ini', encoding='utf-8')

def get_conf(section: str, option: str):
    v = cfg.get(section=section, option=option) if cfg.has_option(section, option) else None
    if v is None:
        v = cfg.get(section='global', option=option) if cfg.has_option('global', option) else None
    return v

dataDir = get_conf('global', 'dataDir')

mongodb_conf = {
    "host": get_conf(section='mongodb', option='host'),
    "port": int(get_conf(section='mongodb', option='port')),
    "db": get_conf(section='mongodb', option='db'),
    "username": get_conf(section='mongodb', option='username'),
    "password": get_conf(section='mongodb', option='password'),
}

influxdb_conf = {
    "host": get_conf(section='influxdb', option='host'),
    "port": int(get_conf(section='influxdb', option='port')),
    "db": get_conf(section='influxdb', option='db'),
    "username": get_conf(section='influxdb', option='username'),
    "password": get_conf(section='influxdb', option='password'),
}

mysql_conf = {
    "host": get_conf(section='mysql', option='host'),
    "port": int(get_conf(section='mysql', option='port')),
    "db": get_conf(section='mysql', option='db'),
    "username": get_conf(section='mysql', option='username'),
    "password": get_conf(section='mysql', option='password'),
}

postgresql_conf = {
    "host": get_conf(section='postgresql', option='host'),
    "port": int(get_conf(section='postgresql', option='port')),
    "db": get_conf(section='postgresql', option='db'),
    "username": get_conf(section='postgresql', option='username'),
    "password": get_conf(section='postgresql', option='password'),
}


class DateEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime.datetime):
            return obj.strftime("%Y-%m-%d %H:%M:%S")
        else:
            return json.JSONEncoder.default(self, obj)


def timestamp_to_utctime(local_time, utc_format='%Y-%m-%dT%H:%M:%SZ'):
    # local_time = int(time.mktime(time.strptime(local_time, "%Y-%m-%d %H:%M:%S")))

    local_tz = pytz.timezone('Asia/Shanghai')
    local_format = "%Y-%m-%d %H:%M:%S"
    time_str = time.strftime(local_format, time.localtime(local_time))
    dt = datetime.datetime.strptime(time_str, local_format)
    local_dt = local_tz.localize(dt, is_dst=None)
    utc_dt = local_dt.astimezone(pytz.utc)
    return utc_dt.strftime(utc_format)


def timestr2timestamp(timestr):
    return int(time.mktime(time.strptime(timestr, "%Y-%m-%d %H:%M:%S")))


def mongodb_export(id: str):
    mongodb = pymongo.MongoClient(host=mongodb_conf['host'], port=mongodb_conf['port'])
    db = mongodb[mongodb_conf['db']]
    collections = db[type]
    report = collections.find_one(id)
    if not report:
        raise Exception(f"报告不存在: {type}")

    # 旧版本6分钟导出,reportCheck
    if type == 'pr_report_data_6mwt' or type == 'pr_report_data_6mst' or type == 'pr_report_data_er':
        # filename = report["personName"] + "_" + report["end_endTime"][:10] + "_" + type
        # dir = f"{report["personName"]}-{report["end_endTime"][:10]}-{type}"
        dir = f"{dataDir}/{report["personName"]}-{id}-{type}"
    # 新版本所有都可以,reportTask
    else:
        if "personName" in report:
            # dir = f"{report["personName"]}__{report["person_zid"]}-{report["end_time"][:10]}-{type}"
            dir = f"{dataDir}/{report["personName"]}__{id}-{report["end_time"][:10]}-{type}"
        else:
            # dir = f"{report["person_name"]}__{report["person_zid"]}-{report["end_time"][:10]}-{type}"
            dir = f"{dataDir}/{report["person_name"]}__{id}-{report["end_time"][:10]}-{type}"
    utils.createIfNotExist(dir, dir=True)
    with open(dir + "/" + type + "_" + report["_id"] + '_mongodb.json', 'w') as fw:
        fw.writelines(json.dumps(report, cls=DateEncoder))
    return report, dir


def influxdb_export(person_zid, start_time, end_time, id, dir: str):
    influxdb = InfluxDBClient(host=influxdb_conf['host'],
                              port=influxdb_conf['port'],
                              username=influxdb_conf['username'],
                              password=influxdb_conf['password'],
                              database=influxdb_conf['db'])
    # 初始化（指定要操作的数据库）
    measurements = [
        ('hs_wave_package', '_wave.json'),
        ('hs_base_package', '_base.json'),
        ('hs_tidal_volume', '_tidal.json'),
        ('hs_teleecg_wave_package', '_teleecg.json'),
        ('hs_all_rates', '_rates.json'),
        ('hs_darma_mattress', '_sleepMattress.json'),
        ('hs_accsteps_point', '_accsteps.json'),
        ('cb_ecg_patch', '_ecg_patch.json'),
    ]
    starttime_utc = timestamp_to_utctime(timestr2timestamp(start_time))
    endtime_utc = timestamp_to_utctime(timestr2timestamp(end_time))
    for measurement in measurements:
        sql = f"SELECT * FROM {measurement[0]} WHERE person_zid = '{person_zid}' AND time >= '{starttime_utc}' and time <= '{endtime_utc}'"
        result = influxdb.query(sql)
        ll = list(result.get_points(measurement=measurement[0]))
        with open(dir + "/" + type + "_" + id + measurement[1], 'w') as fw:
            fw.writelines(json.dumps(ll))


if __name__ == '__main__':
    print("\n")

    ids = [id.strip() for id in get_conf(section="global", option='ids').split(",") if len(id.strip()) > 0]
    type = get_conf(section="global", option='type')
    log.info(f"\nids -->: {ids}\ntype -->: {type}")
    # type = "smwt"
    # type = "sleepStageAhi"
    # type = "sleepMattress"
    # type = "respRebuild"
    # type = "pr_report_data_6mst"
    # type = "pr_report_data_6mwt"
    # type = "sportRecory"
    # type = "hrvPlus"
    # type = "manyTrain"
    # type = "respRebuild"
    # type = "pr_report_data_er"
    # type = "hrv"
    # type = "selfScreen"
    # type = "smst"
    # type = "rpmonitor"
    # type = "ppcsSmwt"
    # type = "tmst"
    # type = "omsst"
    # type = "mentalRecory"
    # type = "climbing"
    # type = "mse"
    # type = "jsyl"
    # type = "physical"

    for id in ids:
        try:
            report, dir = mongodb_export(id)
            # 旧版本6分钟导出,reportCheck
            if type == 'pr_report_data_6mwt' or type == 'pr_report_data_6mst' or type == 'pr_report_data_er':
                influxdb_export(person_zid=report["person_id"],
                                start_time=report["task_startTime"],
                                end_time=report["task_endTime"],
                                id=id,
                                dir=dir)
            # #新版本所有都可以,reportTask
            else:
                influxdb_export(person_zid=report["person_zid"],
                                start_time=report["start_time"],
                                end_time=report["end_time"],
                                id=id,
                                dir=dir)
        except Exception as e:
            log.exception(e)

    ...
