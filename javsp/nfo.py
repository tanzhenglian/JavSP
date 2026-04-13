"""与操作nfo文件相关的功能"""
import os
from datetime import datetime

from lxml.etree import tostring
from lxml.builder import E


from javsp.datatype import MovieInfo
from javsp.config import Cfg


def write_nfo(info: MovieInfo, nfo_file):
    """将存储了影片信息的'info'写入到nfo文件中"""
    # NFO spec: https://kodi.wiki/view/NFO_files/Movies
    nfo = E.movie()
    dic = info.get_info_dic()

    if info.nfo_title:
        nfo.append(E.title(info.nfo_title))
    else:
        nfo.append(E.title(info.title))

    # 仅在标题被处理过时'ori_title'字段才会有值
    if info.ori_title:
        nfo.append(E.originaltitle(info.ori_title))

    # Kodi的文档中评分支持多个来源，但经测试，添加了多个评分时Kodi也只显示了第一个评分
    if info.score:
        nfo.append(E.rating(info.score))

    # outline: Kodi 列表页使用此字段显示简短介绍，MDC 使用标题填充
    title_for_outline = info.nfo_title if info.nfo_title else info.title
    if title_for_outline:
        nfo.append(E.outline(title_for_outline))

    if info.plot:
        nfo.append(E.plot(info.plot))

    # tagline: 部分 Emby 皮肤会在海报下方显示此字段
    if info.plot:
        # 截取 plot 的前100个字符作为 tagline
        tagline_text = info.plot[:100] + ('...' if len(info.plot) > 100 else '')
        nfo.append(E.tagline(tagline_text))

    # 并不是每个数据源都有影片的时长信息（例如airav）
    if info.duration:
        nfo.append(E.runtime(info.duration))

    # thumb字段可以用来为不同的aspect强制指定图片文件名
    # 例如可以将'NoPoster.jpg'指定给'ABC-123.mp4'，而不必按照poster文件名的常规命名规则来
    # 但是Emby不支持此特性，Jellyfin的文档和社区都比较弱，没找到相关说明，推测多半也不支持

    # fanart通常也是通过给fanart图片命名来匹配
    nfo.append(E.mpaa('NC-17'))     # 分级

    # 将DVD ID和CID写入到uniqueid字段
    if info.dvdid:
        nfo.append(E.uniqueid(info.dvdid, type='num', default='true'))
    if info.cid:
        nfo.append(E.uniqueid(info.cid, type='cid'))

    # 番号标签: 便于在 Emby/Jellyfin 中搜索和筛选
    num_id = info.dvdid or info.cid
    if num_id:
        nfo.append(E.num(num_id))

    # 选择要写入的genre数据源字段：将[]作为后备结果，以确保genre结果为None时后续不会抛出异常
    for genre_item in (info.genre_norm, info.genre, []):
        if genre_item:
            break

    genre = genre_item.copy()
    # 添加自定义分类
    for genre_new in Cfg().summarizer.nfo.custom_genres_fields:
        genre.append(genre_new.format(**dic))
    # 分类去重
    genre = list(set(genre))
    # 写入genre分类：优先使用genre_norm。在Jellyfin上，只有genre可以直接跳转，tag不可以
    # 也同时写入tag。TODO: 还没有研究tag和genre在Kodi上的区别
    for i in genre:
        nfo.append(E.genre(i))

    tags = []
    # 添加自定义tag
    for tag_new in Cfg().summarizer.nfo.custom_tags_fields:
            tags.append(tag_new.format(**dic))
    # 添加番号前缀作为 tag（如 IPX），便于在 Emby 中按标签系列浏览
    label = dic.get('label', '')
    if label and label != '---':
        tags.append(label)
    # 去重
    tags = list(set(tags))
    # 写入tag
    for i in tags:
        nfo.append(E.tag(i))

    # Kodi上的country字段没说必须使用国家的代码（比如JP），所以目前暂定直接使用国家名
    nfo.append(E.country('日本'))

    if info.serial:
        # 部分影片有系列。set字段支持overview作为介绍，但是目前没发现有地方可以获取到系列的介绍
        nfo.append(E.set(E.name(info.serial)))

    # label: 标签系列，Emby/Jellyfin 可按此筛选
    if label and label != '---':
        nfo.append(E.label(label))

    if info.director:
        nfo.append(E.director(info.director))

    # 发行日期。文档中关于'year'字段的说明: Do not use. Use <premiered> instead
    if info.publish_date:
        nfo.append(E.premiered(info.publish_date))
        # year: 部分 Kodi 皮肤仍然读取此字段
        year = info.publish_date.split('-')[0]
        if year:
            nfo.append(E.year(year))

    # 原文是 Production studio: 因此这里写入的是影片制作商
    if info.producer:
        nfo.append(E.studio(info.producer))

    # maker: 发行商，与 studio（制作商）区分，Emby/Jellyfin 部分皮肤会显示此字段
    if info.publisher:
        nfo.append(E.maker(info.publisher))

    # website: 数据源页面的 URL，便于在媒体库中快速跳转到来源网站
    if info.url:
        nfo.append(E.website(info.url))

    # trailer 预告片
    if info.preview_video:
        nfo.append(E.trailer(info.preview_video))

    # dateadded: 入库时间，Jellyfin "最近添加" 排序依赖此字段
    nfo.append(E.dateadded(datetime.now().strftime('%Y-%m-%d %H:%M:%S')))

    # art 块: 显式指定 poster 和 fanart 的文件名，Emby/Jellyfin 据此关联封面图
    nfo_dir = os.path.dirname(nfo_file)
    poster_pattern = Cfg().summarizer.cover.basename_pattern
    fanart_pattern = Cfg().summarizer.fanart.basename_pattern
    poster_name = poster_pattern.format(**dic) + '.jpg'
    fanart_name = fanart_pattern.format(**dic) + '.jpg'
    art = E.art()
    art.append(E.poster(poster_name))
    art.append(E.fanart(fanart_name))
    nfo.append(art)

    # TODO: fileinfo 字段，看起来可以给定字幕语言和类型，留待开发

    # 写入演员名。Kodi支持用thumb显示演员头像，如果能获取到演员头像也一并写入
    # 同时添加 type 子标签，便于 Emby 区分男女演员
    if info.actress:
        for i in info.actress:
            if (info.actress_pics) and (i in info.actress_pics):
                nfo.append(E.actor(
                    E.name(i),
                    E.thumb(info.actress_pics[i]),
                    E.type('Actor')
                ))
            else:
                nfo.append(E.actor(
                    E.name(i),
                    E.type('Actor')
                ))

    with open(nfo_file, 'wt', encoding='utf-8') as f:
        f.write(tostring(nfo, encoding='unicode', pretty_print=True,
                         doctype='<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'))


if __name__ == "__main__":
    import pretty_errors
    pretty_errors.configure(display_link=True)
    info = MovieInfo(from_file=R'unittest\data\IPX-177 (javbus).json')
    write_nfo(info)
