FROM php:8.2-apache
WORKDIR /var/www/html
COPY assets ./public/assets
COPY public/index.php ./public/index.php
COPY index.php config.php ./
COPY src ./src
COPY views ./views
COPY scripts/*.php ./scripts/
COPY docker/entrypoint.sh /usr/local/bin/lums-entrypoint
COPY docker/php.ini /usr/local/etc/php/conf.d/lums.ini
COPY docker/servername.conf /etc/apache2/conf-available/lums-servername.conf
COPY deploy/lan/site.conf /etc/apache2/sites-available/000-default.conf
RUN chmod +x /usr/local/bin/lums-entrypoint && mkdir -p storage/sessions && chown -R www-data:www-data storage \
    && a2enconf lums-servername && a2enmod ssl headers && php -r 'exit(extension_loaded("pdo_sqlite")?0:1);'
ENTRYPOINT ["lums-entrypoint"]
CMD ["apache2-foreground"]
